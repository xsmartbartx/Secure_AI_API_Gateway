# NEXORA Gateway

A hosted, governed entry point for AI model calls: one key, authentication, rate limits, monthly quota, and an audit log, with a dashboard. Standalone product of the NEXORA platform (gateway.onenexora.com).

```
apps/api   FastAPI data plane (/v1/chat, /v1/chat/completions) + control plane (/api/*) + NEXORA Core plan sync
apps/web   Next.js dashboard and marketing site
docs/legacy  earlier Kong/Kubernetes/DeepSeek experiments (unused)
replica/   product planning: recon, architecture, schema, design tokens, test plan, parity, launch
```

## Run locally
```bash
# terminal 1: the API (from the repository root)
(cd apps/api && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.lock && .venv/bin/uvicorn app.main:app --port 8000)   # dev auth + mock upstream, SQLite

# terminal 2: the web app (also from the repository root)
(cd apps/web && npm install && npm run dev)           # http://localhost:3000 (uses .env.local, see .env.example)
```
Tests: `cd apps/api && .venv/bin/python -m pytest -q` (212 tests; Redis limiter tests also run with `REDIS_TEST_URL`).
Tests against real services (optional, skipped when unset):
```bash
# Redis limiter tests: any throwaway Redis
REDIS_TEST_URL=redis://127.0.0.1:6379/15 .venv/bin/python -m pytest tests/test_redis_limiter.py

# Whole API suite on Postgres instead of SQLite
DATABASE_URL=postgresql+asyncpg://postgres:<password>@127.0.0.1:5432/gateway_test .venv/bin/python -m pytest -q
```
Tests set `DB_DISABLE_POOL=1` (a connection pool is bound to one event loop, and each test has its own). Quota, key-limit and provider-cap checks run under a per-organization lock (`lock_org` in `app/db.py`), so parallel calls and workers cannot overshoot; leave `DB_DISABLE_POOL` unset in production.
Browser tests (Playwright, real Chrome) and accessibility scans (axe): `cd apps/web && npm run e2e` (starts its own API and web server on ports 8411/3411).
CI (`.github/workflows/ci.yml`) runs all of this on every pull request and on pushes to `main`: API lint, tests, migrations (up, check, down) and `pip-audit` on Python 3.11 and 3.12; web typecheck, build and `npm audit`; and the browser suite.
With no upstream key set, dev mode answers from a built-in mock so the full loop works offline. Set `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` for a real provider.

## First call
Create a key in the dashboard (`/app/keys`), then:
```bash
curl http://localhost:8000/v1/chat \
  -H "Authorization: Bearer nx_live_..." -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hello"}]}'
```
`POST /v1/chat/completions` accepts the same body and answers in OpenAI shape. Errors: `{"error":{"code","message","request_id"}}`.

## Status
Beta. Built: hashed keys, rate limit, quota, logs, playground, plans bought in the NEXORA Console and synced from NEXORA Core (push + hourly pull), dashboard. Streaming: add `"stream": true` to get Server-Sent Events of OpenAI-style chunks ending in `data: [DONE]`. Not built: machine-learning detection, custom detection rules, SIEM export and webhooks, routing and fallback across providers. SSO (NEXORA account login) is built but not yet verified against the live account. See `replica/backend.md` and `replica/parity.md`.
Production needs: Postgres (`alembic upgrade head`), Redis, NEXORA SSO JWKS, `NEXORA_SYNC_SECRET` (shared with Core). See `.env.example`.

MIT License.
