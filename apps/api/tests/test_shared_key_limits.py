"""Calls on NEXORA's shared provider keys are bounded; calls on a customer's own key are not."""
import os
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_gateway.db")

import json
import httpx
import pytest
from pydantic import ValidationError
from httpx import ASGITransport, AsyncClient

from app import providers
from app.config import Settings, settings
from app.db import Base, engine
from app.main import app
from app.routers import data

OWNER = {"x-dev-org": "org_shared", "x-dev-user": "owner"}
HELLO = [{"role": "user", "content": "hello"}]
sent: list[dict] = []  # the JSON bodies the upstream received


def upstream(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/models"):
        return httpx.Response(200, json={"data": []})
    sent.append(json.loads(request.content))
    if "anthropic" in request.url.host:
        return httpx.Response(200, json={"id": "m", "model": "x", "content": [{"type": "text", "text": "hi"}], "stop_reason": "end_turn", "usage": {"input_tokens": 1, "output_tokens": 1}})
    return httpx.Response(200, json={"id": "c", "model": "x", "choices": [{"index": 0, "message": {"role": "assistant", "content": "hi"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})


@pytest.fixture(autouse=True)
async def fresh(monkeypatch):
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
        await c.run_sync(Base.metadata.create_all)
    sent.clear()
    t = httpx.MockTransport(upstream)
    monkeypatch.setattr(providers, "TRANSPORT", t)
    monkeypatch.setattr(data.ADAPTERS["anthropic"], "transport", t)
    monkeypatch.setattr(data.ADAPTERS["openai"], "transport", t)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-shared")
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-shared")


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        c.headers["authorization"] = "Bearer " + (await c.post("/api/keys", json={"name": "k"}, headers=OWNER)).json()["secret"]
        yield c


async def chat(client, **body):
    return await client.post("/v1/chat", json={"messages": HELLO, **body})


async def test_a_default_call_runs_on_haiku_without_temperature_or_thinking(client):
    assert (await chat(client)).status_code == 200
    assert sent == [{"model": "claude-haiku-5-5", "messages": HELLO, "max_tokens": 1024, "thinking": {"type": "disabled"}}]


async def test_a_temperature_the_caller_asked_for_is_passed_on(client):
    assert (await chat(client, temperature=1)).status_code == 200
    assert sent[0]["temperature"] == 1


@pytest.mark.parametrize("body, status, code", [
    ({"model": "claude-opus-5-5"}, 403, "model_not_included"),
    ({"max_tokens": 1025}, 422, "max_tokens_too_large"),
    ({"messages": [{"role": "user", "content": "x" * 60_000}, {"role": "user", "content": "x" * 40_001}]}, 413, "input_too_large"),
])
async def test_the_shared_key_refuses_calls_over_its_limits(client, body, status, code):
    r = await chat(client, **body)
    assert (r.status_code, r.json()["error"]["code"]) == (status, code)
    assert sent == []  # refused before anything was sent, so nothing was spent
    assert (await client.get("/api/me", headers=OWNER)).json()["usage"]["used"] == 0


async def test_calls_at_the_limits_go_through(client):
    assert (await chat(client, max_tokens=1024, messages=[{"role": "user", "content": "x" * 100_000}])).status_code == 200


async def test_openai_gets_the_output_cap_when_the_caller_names_none(client):
    assert (await chat(client, provider="openai")).status_code == 200
    assert sent[0]["max_tokens"] == 1024


async def test_an_operator_can_allow_more_models(client, monkeypatch):
    monkeypatch.setattr(settings, "SHARED_KEY_MODELS", "claude-haiku-5-5, claude-sonnet-5-5")
    assert (await chat(client, model="claude-sonnet-5-5")).status_code == 200
    assert "thinking" not in sent[0]


async def test_a_customers_own_key_is_not_limited(client):
    r = await client.post("/api/providers", json={"provider": "anthropic", "label": "main", "api_key": "sk-ant-AAAA1111own"}, headers=OWNER)
    assert r.status_code < 300, r.text
    r = await chat(client, model="claude-opus-5-5", max_tokens=8000, messages=[{"role": "user", "content": "x" * 150_000}])
    assert r.status_code == 200
    assert (sent[0]["model"], sent[0]["max_tokens"]) == ("claude-opus-5-5", 8000)


async def test_a_call_the_policy_blocks_is_still_recorded_as_a_policy_block(client):
    r = await client.put("/api/policies/model_allow", json={"mode": "enforce", "models": ["claude-haiku-*"]}, headers=OWNER)
    assert r.status_code == 200, r.text
    r = await chat(client, model="claude-opus-5-5")  # over the shared key's limits as well
    assert (r.status_code, r.json()["error"]["code"]) == (403, "model_not_allowed")
    events = (await client.get("/api/security-events", headers=OWNER)).json()
    assert "policy_denied" in json.dumps(events)
    assert sent == []


async def test_the_input_limit_counts_the_masked_text_that_is_sent(client):
    r = await client.put("/api/policies/dlp", json={"mode": "enforce", "detectors": ["email"], "action": "mask"}, headers=OWNER)
    assert r.status_code == 200, r.text
    r = await chat(client, messages=[{"role": "user", "content": "a@b.co " * 10_000}])  # 70,000 characters, 170,000 once masked
    assert (r.status_code, r.json()["error"]["code"]) == (413, "input_too_large")
    assert sent == []


@pytest.mark.parametrize("name", ["SHARED_KEY_MAX_OUTPUT_TOKENS", "SHARED_KEY_MAX_INPUT_CHARS"])
def test_a_limit_of_zero_is_refused_at_startup(name):
    with pytest.raises(ValidationError):
        Settings(**{name: 0})
