"""The platform owner's cross-organization view: pinned by NEXORA user id, a 404 for everyone else, every read audited."""
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.config import settings
from app.core_plans import apply_core_plan
from app.db import Base, OwnerAuditEvent, SessionLocal, engine
from app.main import app

BOSS = {"x-dev-user": "user_boss"}


def who(user, org):
    return {"x-dev-org": org, "x-dev-user": user}


@pytest.fixture(autouse=True)
async def fresh():
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
        await c.run_sync(Base.metadata.create_all)


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        yield c


@pytest.fixture
def pinned(monkeypatch):
    monkeypatch.setattr(settings, "NEXORA_OWNER_USER_IDS", "user_boss, user_other")


async def _audit() -> list[OwnerAuditEvent]:
    async with SessionLocal() as s:
        return list((await s.execute(select(OwnerAuditEvent).order_by(OwnerAuditEvent.ts))).scalars())


async def test_everyone_gets_404_while_the_pin_is_empty(client):
    for path in ("/api/owner/overview", "/api/owner/orgs"):
        assert (await client.get(path, headers=BOSS)).status_code == 404


async def test_org_owners_and_strangers_get_404(client, pinned):
    await client.get("/api/me", headers=who("alice", "org_a"))  # alice owns org_a, but is not the platform owner
    for headers in ({}, who("alice", "org_a"), {"x-dev-user": "user_mallory"}):
        assert (await client.get("/api/owner/orgs", headers=headers)).status_code == 404
    assert await _audit() == []


async def test_owner_sees_every_org_and_each_read_is_audited(client, pinned):
    await client.get("/api/me", headers=who("alice", "org_a"))
    await client.get("/api/me", headers=who("bob", "org_b"))
    await client.post("/api/keys", json={"name": "ci"}, headers=who("bob", "org_b"))

    assert (await client.get("/api/me", headers=who("bob", "org_b"))).json()["platform_owner"] is False
    assert (await client.get("/api/me", headers={**BOSS, "x-dev-org": "org_boss"})).json()["platform_owner"] is True
    ov = (await client.get("/api/owner/overview", headers=BOSS)).json()
    assert ov["organizations"] == 3 and ov["people"] == 3 and ov["active_keys"] == 1

    listing = (await client.get("/api/owner/orgs", headers=BOSS)).json()
    assert listing["total"] == 3 and {o["external_org_id"] for o in listing["items"]} == {"org_a", "org_b", "org_boss"}
    found = (await client.get("/api/owner/orgs", params={"q": "bob@"}, headers=BOSS)).json()
    assert [o["external_org_id"] for o in found["items"]] == ["org_b"]

    org_b = found["items"][0]["id"]
    detail = (await client.get(f"/api/owner/orgs/{org_b}", headers=BOSS)).json()
    assert [m["email"] for m in detail["members"]] == ["bob@dev.local"]
    assert detail["keys"][0]["name"] == "ci" and "key_hash" not in detail["keys"][0]
    assert (await client.get("/api/owner/orgs/nope", headers=BOSS)).status_code == 404

    events = await _audit()
    assert [e.subject for e in events][:1] == ["overview"]
    assert len(events) == 4 and all(e.external_user_id == "user_boss" and e.action == "owner.viewed" for e in events)
    assert events[-1].org_id == org_b


async def test_owner_reads_do_not_create_an_org_or_membership(client, pinned):
    await client.get("/api/owner/overview", headers=BOSS)
    assert (await client.get("/api/owner/orgs", headers=BOSS)).json()["total"] == 0


async def test_the_owner_sees_the_plan_core_gave(client, pinned):
    await client.get("/api/me", headers=who("alice", "org_CorePlanOwner1"))
    async with SessionLocal() as s:
        await apply_core_plan(s, "org_CorePlanOwner1", "business", as_of=1, current_period_end=1_800_000_000)
        await s.commit()
    row = (await client.get("/api/owner/orgs", headers=BOSS)).json()["items"][0]
    assert row["plan"] == "business"
    sub = (await client.get(f"/api/owner/orgs/{row['id']}", headers=BOSS)).json()["subscription"]
    assert (sub["plan"], sub["status"], sub["current_period_end"][:10]) == ("business", "active", "2027-01-15")
