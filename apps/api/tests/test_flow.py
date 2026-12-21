import os

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_gateway.db"
os.environ["ENV"] = "dev"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""

import pytest
from httpx import ASGITransport, AsyncClient

from app.db import Base, Organization, SessionLocal, engine
from app.main import app

DEV = {"x-dev-org": "org_a", "x-dev-user": "alice"}


@pytest.fixture(autouse=True)
async def fresh_db():
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
        await c.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c


async def make_key(client, headers=DEV, rpm=60):
    r = await client.post("/api/keys", json={"name": "t", "rpm_limit": rpm}, headers=headers)
    assert r.status_code == 201
    return r.json()


async def test_first_call_loop(client):
    k = await make_key(client)
    assert k["secret"].startswith("nx_live_")
    r = await client.post("/v1/chat", json={"messages": [{"role": "user", "content": "hi"}]},
                          headers={"authorization": f"Bearer {k['secret']}"})
    assert r.status_code == 200
    assert r.json()["choices"][0]["message"]["content"].startswith("[mock]")
    assert r.headers["x-nexora-request-id"].startswith("req_")
    logs = (await client.get("/api/logs", headers=DEV)).json()["items"]
    assert len(logs) == 1
    assert logs[0]["decision"] == "allow"
    keys = (await client.get("/api/keys", headers=DEV)).json()["items"]
    assert "secret" not in keys[0]
    assert keys[0]["last_used_at"]


async def test_bad_key_envelope(client):
    r = await client.post("/v1/chat", json={"messages": [{"role": "user", "content": "x"}]},
                          headers={"authorization": "Bearer nx_live_nope"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_key"


async def test_revoked_key_rejected(client):
    k = await make_key(client)
    await client.post(f"/api/keys/{k['id']}/revoke", headers=DEV)
    r = await client.post("/v1/chat", json={"messages": [{"role": "user", "content": "x"}]},
                          headers={"authorization": f"Bearer {k['secret']}"})
    assert r.status_code == 401


async def test_rate_limit(client):
    k = await make_key(client, rpm=2)
    h = {"authorization": f"Bearer {k['secret']}"}
    body = {"messages": [{"role": "user", "content": "x"}]}
    codes = [(await client.post("/v1/chat", json=body, headers=h)).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


async def test_org_isolation(client):
    k = await make_key(client)
    await client.post("/v1/chat", json={"messages": [{"role": "user", "content": "x"}]},
                      headers={"authorization": f"Bearer {k['secret']}"})
    other = {"x-dev-org": "org_b", "x-dev-user": "bob"}
    assert (await client.get("/api/logs", headers=other)).json()["items"] == []
    assert (await client.get("/api/keys", headers=other)).json()["items"] == []
    assert (await client.post(f"/api/keys/{k['id']}/revoke", headers=other)).status_code == 404


async def test_quota(client):
    k = await make_key(client)
    h = {"authorization": f"Bearer {k['secret']}"}
    body = {"messages": [{"role": "user", "content": "x"}]}
    from app.db import SessionLocal, Organization
    async with SessionLocal() as s:
        from sqlalchemy import select
        org = (await s.execute(select(Organization))).scalar_one()
        org.monthly_call_quota = 1
        await s.commit()
    assert (await client.post("/v1/chat", json=body, headers=h)).status_code == 200
    r = await client.post("/v1/chat", json=body, headers=h)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "quota_exceeded"


async def test_viewer_cannot_create_key(client):
    await make_key(client)  # alice becomes owner
    r = await client.post("/api/keys", json={"name": "x"}, headers={"x-dev-org": "org_a", "x-dev-user": "v", "x-dev-role": "viewer"})
    assert r.status_code == 403


async def test_openai_alias_and_validation(client):
    k = await make_key(client)
    h = {"authorization": f"Bearer {k['secret']}"}
    r = await client.post("/v1/chat/completions", json={"messages": [{"role": "user", "content": "x"}]}, headers=h)
    assert r.json()["object"] == "chat.completion"
    r = await client.post("/v1/chat", json={"messages": []}, headers=h)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


async def test_playground_logs_without_key(client):
    r = await client.post("/api/playground", json={"prompt": "hello"}, headers=DEV)
    assert r.status_code == 200
    assert "[mock]" in r.json()["choices"][0]["message"]["content"]
    logs = (await client.get("/api/logs", headers=DEV)).json()["items"]
    assert len(logs) == 1
    assert logs[0]["key_id"] is None


# ---- billing: plans come from NEXORA Core ----
import asyncio, hashlib, hmac, json, time
from sqlalchemy import select
from app.config import settings

CORE_SECRET = "core-sync-secret"
NX_ORG = "org_3JrR6jz7rWgsWOms5NHYU"
NX = {"x-dev-org": NX_ORG, "x-dev-user": "alice"}


def _core(payload: dict, secret=CORE_SECRET, ts=None):
    body = json.dumps(payload).encode()
    t = str(ts or int(time.time()))
    sig = hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
    return body, {"x-nexora-timestamp": t, "x-nexora-signature": sig, "content-type": "application/json"}


def _plan(plan="starter", as_of=None, org=NX_ORG, **extra):
    return {"clerk_org_id": org, "product": "gateway", "plan_id": plan, "as_of": as_of or int(time.time()),
            "current_period_end": None, "complimentary": False, **extra}


async def test_core_push_is_404_until_the_secret_is_set(client, monkeypatch):
    monkeypatch.setattr(settings, "NEXORA_SYNC_SECRET", "")
    body, h = _core(_plan())
    assert (await client.post("/internal/org-plan", content=body, headers=h)).status_code == 404


async def test_core_push_rejects_bad_or_old_signatures(client, monkeypatch):
    monkeypatch.setattr(settings, "NEXORA_SYNC_SECRET", CORE_SECRET)
    body, h = _core(_plan(), secret="wrong")
    assert (await client.post("/internal/org-plan", content=body, headers=h)).status_code == 401
    body, h = _core(_plan(), ts=int(time.time()) - 3600)
    assert (await client.post("/internal/org-plan", content=body, headers=h)).status_code == 401
    body, h = _core(_plan(plan="platinum"))
    assert (await client.post("/internal/org-plan", content=body, headers=h)).status_code == 400


async def test_core_push_sets_the_plan_and_ignores_older_updates(client, monkeypatch):
    monkeypatch.setattr(settings, "NEXORA_SYNC_SECRET", CORE_SECRET)
    await make_key(client, headers=NX)
    now = int(time.time())
    body, h = _core(_plan("pro", as_of=now))
    assert (await client.post("/internal/org-plan", content=body, headers=h)).json() == {"status": "applied"}
    me = (await client.get("/api/me", headers=NX)).json()["org"]
    assert (me["plan"], me["quota"], me["retention_days"]) == ("pro", 12000, 90)
    body, h = _core(_plan("free", as_of=now - 10))
    assert (await client.post("/internal/org-plan", content=body, headers=h)).json() == {"status": "stale"}
    assert (await client.get("/api/me", headers=NX)).json()["org"]["plan"] == "pro"
    body, h = _core(_plan("free", as_of=now + 1))
    assert (await client.post("/internal/org-plan", content=body, headers=h)).json() == {"status": "applied"}
    assert (await client.get("/api/me", headers=NX)).json()["org"]["quota"] == 100


async def test_a_plan_bought_before_the_first_visit_applies_on_it(client, monkeypatch):
    monkeypatch.setattr(settings, "NEXORA_SYNC_SECRET", CORE_SECRET)
    body, h = _core(_plan("business"))
    assert (await client.post("/internal/org-plan", content=body, headers=h)).json() == {"status": "pending"}
    me = (await client.get("/api/me", headers=NX)).json()["org"]
    assert (me["plan"], me["quota"]) == ("business", 60000)


async def test_billing_state_links_to_the_nexora_console(client):
    b = (await client.get("/api/billing", headers=DEV)).json()
    assert b["plan"] == "free" and b["manage_url"] == "https://console.onenexora.com/billing"


async def test_the_stripe_routes_are_gone(client):
    for path in ("/api/billing/checkout", "/api/billing/portal", "/webhooks/stripe"):
        assert (await client.post(path, headers=DEV)).status_code in (404, 405), path


async def test_pull_applies_core_list_and_frees_unlisted_orgs(client, monkeypatch):
    import httpx
    from app import core_plans
    monkeypatch.setattr(settings, "NEXORA_SYNC_SECRET", CORE_SECRET)
    await make_key(client, headers=NX)
    other = {"x-dev-org": "org_OtherOrganization1", "x-dev-user": "bob"}
    await make_key(client, headers=other)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"], seen["ts"], seen["sig"] = request.url.path, request.headers["x-nexora-timestamp"], request.headers["x-nexora-signature"]
        return httpx.Response(200, json={"entitlements": [
            {"org_id": NX_ORG, "product": "gateway", "plan_id": "scale", "current_period_end": None, "complimentary": True},
            {"org_id": "not-an-org", "plan_id": "pro"}]})

    counts = await core_plans.sync_once(transport=httpx.MockTransport(handler))
    assert counts["applied"] == 1 and counts["skipped"] == 1
    assert seen["path"] == core_plans.PULL_PATH
    assert seen["sig"] == core_plans.sign_pull(CORE_SECRET, int(seen["ts"]))
    assert (await client.get("/api/me", headers=NX)).json()["org"]["quota"] == 300000
    assert (await client.get("/api/billing", headers=NX)).json()["complimentary"] is True

    empty = httpx.MockTransport(lambda r: httpx.Response(200, json={"entitlements": []}))
    time.sleep(1)  # as_of is in whole seconds
    assert (await core_plans.sync_once(transport=empty))["freed"] == 1
    assert (await client.get("/api/me", headers=NX)).json()["org"]["plan"] == "free"
    assert (await client.get("/api/me", headers=other)).json()["org"]["plan"] == "free"


async def _pull(entitlements):
    import httpx
    from app import core_plans
    return await core_plans.sync_once(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"entitlements": entitlements})))


async def test_core_push_refuses_malformed_and_oversized_bodies(client, monkeypatch):
    monkeypatch.setattr(settings, "NEXORA_SYNC_SECRET", CORE_SECRET)
    no_as_of = {k: v for k, v in _plan().items() if k != "as_of"}  # would erase the version older updates are checked against
    for payload in (_plan(plan=["pro"]), no_as_of, [1]):
        body, h = _core(payload)
        assert (await client.post("/internal/org-plan", content=body, headers=h)).status_code == 400, payload
    read = 0

    async def endless():
        nonlocal read
        for _ in range(100):
            read += 1
            yield b"x" * 1000
    assert (await client.post("/internal/org-plan", content=endless(), headers=_core(_plan())[1])).status_code == 401
    assert read < 100


async def test_pull_keeps_the_plan_of_an_org_listed_with_unusable_values(client, monkeypatch):
    monkeypatch.setattr(settings, "NEXORA_SYNC_SECRET", CORE_SECRET)
    await make_key(client, headers=NX)
    body, h = _core(_plan("pro", as_of=int(time.time()) - 60))
    await client.post("/internal/org-plan", content=body, headers=h)
    assert (await _pull([{"org_id": NX_ORG, "plan_id": "platinum"}]))["freed"] == 0
    assert await _pull(["not an entry"]) is None  # refused as a whole: it could stand for any organization
    assert await _pull([{"plan_id": "pro"}]) is None
    assert await _pull([{"org_id": "", "plan_id": "pro"}]) is None
    assert (await client.get("/api/me", headers=NX)).json()["org"]["plan"] == "pro"


async def test_pull_frees_a_plan_that_predates_core_billing(client, monkeypatch):
    monkeypatch.setattr(settings, "NEXORA_SYNC_SECRET", CORE_SECRET)
    await make_key(client, headers=NX)
    async with SessionLocal() as s:  # a Starter from the Gateway's own Stripe days: no core_plans row
        org = (await s.execute(select(Organization))).scalar_one()
        org.plan, org.monthly_call_quota = "starter", 1500
        await s.commit()
    assert (await _pull([]))["freed"] == 1
    me = (await client.get("/api/me", headers=NX)).json()["org"]
    assert (me["plan"], me["quota"]) == ("free", 100)


async def test_the_free_quota_setting_applies_to_synced_orgs_too(client, monkeypatch):
    monkeypatch.setattr(settings, "NEXORA_SYNC_SECRET", CORE_SECRET)
    monkeypatch.setattr(settings, "FREE_MONTHLY_QUOTA", 500)
    assert (await client.get("/api/me", headers=NX)).json()["org"]["quota"] == 500
    body, h = _core(_plan("free"))
    await client.post("/internal/org-plan", content=body, headers=h)
    assert (await client.get("/api/me", headers=NX)).json()["org"]["quota"] == 500


async def test_a_push_during_the_first_visit_is_not_lost(client, monkeypatch):
    monkeypatch.setattr(settings, "NEXORA_SYNC_SECRET", CORE_SECRET)
    for i in range(10):
        org = f"org_FirstVisitRace{i}"
        body, h = _core(_plan("pro", org=org))
        who = {"x-dev-org": org, "x-dev-user": "alice"}
        await asyncio.gather(client.get("/api/me", headers=who), client.post("/internal/org-plan", content=body, headers=h))
        assert (await client.get("/api/me", headers=who)).json()["org"]["plan"] == "pro"


async def test_concurrent_pushes_end_on_the_newest(client, monkeypatch):
    monkeypatch.setattr(settings, "NEXORA_SYNC_SECRET", CORE_SECRET)
    await make_key(client, headers=NX)
    now = int(time.time())
    pushes = [_core(_plan("scale" if i == 9 else "starter", as_of=now + i)) for i in range(10)]
    await asyncio.gather(*(client.post("/internal/org-plan", content=b, headers=h) for b, h in reversed(pushes)))
    assert (await client.get("/api/me", headers=NX)).json()["org"]["plan"] == "scale"


async def test_a_core_outage_keeps_the_last_plan(client, monkeypatch):
    import httpx
    from app import core_plans
    monkeypatch.setattr(settings, "NEXORA_SYNC_SECRET", CORE_SECRET)
    body, h = _core(_plan("pro"))
    await client.post("/internal/org-plan", content=body, headers=h)
    down = httpx.MockTransport(lambda r: httpx.Response(503))
    assert await core_plans.sync_once(transport=down) is None
    assert (await client.get("/api/me", headers=NX)).json()["org"]["plan"] == "pro"


# ---- bugs found by replica-test (written failing first) ----
async def test_B1_blank_key_name_rejected(client):
    r = await client.post("/api/keys", json={"name": "   "}, headers=DEV)
    assert r.status_code == 422


async def test_B2_timestamps_are_utc_aware(client):
    k = await make_key(client)
    assert k["created_at"].endswith("Z") or "+00:00" in k["created_at"]
    await client.post("/v1/chat", json={"messages": [{"role": "user", "content": "x"}]}, headers={"authorization": f"Bearer {k['secret']}"})
    ts = (await client.get("/api/logs", headers=DEV)).json()["items"][0]["ts"]
    assert ts.endswith("Z") or "+00:00" in ts


async def test_B5_invalid_json_message(client):
    k = await make_key(client)
    r = await client.post("/v1/chat", content=b"nope", headers={"authorization": f"Bearer {k['secret']}", "content-type": "application/json"})
    assert r.status_code == 422
    assert r.json()["error"]["message"].startswith("Request body is not valid JSON")


# ---- found by the Playwright suite: the dashboard fires several requests at once on a user's first visit ----
async def test_B6_concurrent_first_requests_provision_one_org(client):
    import asyncio
    hdr = {"x-dev-org": "org_race", "x-dev-user": "racer"}
    rs = await asyncio.gather(*[client.get(p, headers=hdr) for p in ["/api/me", "/api/keys", "/api/overview", "/api/logs", "/api/me", "/api/usage"]])
    assert [r.status_code for r in rs] == [200] * 6, [r.text for r in rs if r.status_code != 200]
    from app.db import Member, Organization, SessionLocal
    from sqlalchemy import func, select
    async with SessionLocal() as s:
        assert (await s.execute(select(func.count()).select_from(Organization).where(Organization.external_org_id == "org_race"))).scalar_one() == 1
        assert (await s.execute(select(func.count()).select_from(Member).where(Member.external_user_id == "racer"))).scalar_one() == 1


async def test_B7_csv_filename_is_readable_by_the_browser(client):
    # the web app (gateway.onenexora.com) and the API (api.onenexora.com) are different origins: the filename header must be exposed
    r = await client.get("/api/usage?format=csv", headers={**DEV, "origin": "http://localhost:3000"})
    assert "content-disposition" in r.headers.get("access-control-expose-headers", "").lower()
