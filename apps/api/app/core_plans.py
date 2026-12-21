"""NEXORA Core tells the Gateway which plan each organization has.

Core owns billing for every NEXORA product (checkout, Customer Portal and the Stripe webhook live there; see NEXORA's
ADR-0021). Two paths keep the Gateway in step, both signed with the shared `NEXORA_SYNC_SECRET`:

* push: Core calls `POST /internal/org-plan` when a subscription changes. The body is signed as
  `hex(HMAC-SHA256(secret, "<unix-seconds>.<body>"))` in `X-Nexora-Signature`, with `X-Nexora-Timestamp`.
* pull: every `CORE_PLAN_SYNC_MINUTES` the Gateway reads `GET /v1/internal/entitlements/gateway`, signed over
  `"<unix-seconds>.GET <path>"`. An organization Core does not list is on Free. This heals a missed push.

A plan is stored per NEXORA (Clerk) organization id in `core_plans`, so a plan for an organization that has not
opened the Gateway yet applies the moment it does. An update older (`as_of`) than one already applied is ignored.
Empty secret: both paths are off and organizations keep the plan they have.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import hmac
import logging
import re
import time
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import CorePlan, Organization, SessionLocal, lock_external_org
from app.plans import PLANS, quota_for

log = logging.getLogger("gateway.core_plans")

PULL_PATH = "/v1/internal/entitlements/gateway"
MAX_SKEW_SECONDS = 300
ORG_ID = re.compile(r"^org_[A-Za-z0-9]{10,64}$")


def _mac(secret: str, message: str) -> str:
    return hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()


def verify(secret: str, timestamp: str | None, signature: str | None, body: bytes, now: float | None = None) -> bool:
    if not secret or not timestamp or not signature or not timestamp.isdigit():
        return False
    if abs((time.time() if now is None else now) - int(timestamp)) > MAX_SKEW_SECONDS:
        return False
    expected = _mac(secret, f"{timestamp}.{body.decode('utf-8', 'replace')}")
    return hmac.compare_digest(expected, signature)


def sign_pull(secret: str, timestamp: int, path: str = PULL_PATH) -> str:
    return _mac(secret, f"{timestamp}.GET {path}")


def _seconds(value: object) -> bool:
    return value is None or (isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 10**11)


def valid(org_id: object, plan_id: object, as_of: object, period_end: object, complimentary: object) -> bool:
    return (isinstance(org_id, str) and bool(ORG_ID.match(org_id)) and isinstance(plan_id, str) and plan_id in PLANS
            and as_of is not None and _seconds(as_of) and _seconds(period_end) and isinstance(complimentary, bool))


def _to_dt(seconds: int | None) -> dt.datetime | None:
    return dt.datetime.fromtimestamp(seconds, dt.timezone.utc) if seconds else None


async def apply_core_plan(s: AsyncSession, org_id: str, plan_id: str, *, as_of: int,
                          current_period_end: int | None = None, complimentary: bool = False) -> str:
    """Store the plan Core gave `org_id` and apply it to the organization if it exists.
    Returns "applied", "pending" (no Gateway organization yet) or "stale" (a newer update was already applied)."""
    await lock_external_org(s, org_id)
    row = await s.get(CorePlan, org_id, populate_existing=True)  # re-read under the lock
    if row is not None and row.as_of is not None and as_of < row.as_of:
        return "stale"
    if row is None:
        row = CorePlan(external_org_id=org_id)
        s.add(row)
    row.plan, row.as_of, row.complimentary = plan_id, as_of, complimentary
    row.current_period_end = _to_dt(current_period_end)
    org = (await s.execute(select(Organization).where(Organization.external_org_id == org_id))).scalar_one_or_none()
    if org is None:
        return "pending"
    org.plan, org.monthly_call_quota = plan_id, quota_for(plan_id)
    return "applied"


async def apply_core_plan_list(s: AsyncSession, entitlements: list[dict[str, Any]], *, as_of: int) -> dict[str, int]:
    """Apply Core's full list. An organization with a paid plan here that Core does not list goes to Free, also when that
    plan predates Core billing. One that Core lists with values we cannot use keeps the plan it has."""
    counts = {"applied": 0, "pending": 0, "stale": 0, "freed": 0, "skipped": 0}
    listed = {e["org_id"] for e in entitlements}
    for e in entitlements:
        org_id, plan_id = e["org_id"], e.get("plan_id")
        end, comp = e.get("current_period_end"), e.get("complimentary", False)
        if not valid(org_id, plan_id, as_of, end, comp):
            counts["skipped"] += 1
            continue
        counts[await apply_core_plan(s, org_id, plan_id, as_of=as_of, current_period_end=end, complimentary=comp)] += 1
    paid = set((await s.execute(select(CorePlan.external_org_id).where(CorePlan.plan != "free"))).scalars())
    paid |= set((await s.execute(select(Organization.external_org_id).where(Organization.plan != "free", Organization.external_org_id.is_not(None)))).scalars())
    for org_id in paid - listed:
        if await apply_core_plan(s, org_id, "free", as_of=as_of) != "stale":
            counts["freed"] += 1
    return counts


def plan_for_new_org(row: CorePlan | None) -> tuple[str, int]:
    plan = row.plan if row is not None else "free"
    return plan, quota_for(plan)


class CorePullError(Exception):
    """Core could not be read; nothing was applied."""


async def fetch_core_plans(secret: str, api_url: str, *, now: int | None = None,
                           transport: httpx.AsyncBaseTransport | None = None) -> list[dict[str, Any]]:
    ts = int(time.time()) if now is None else now
    headers = {"X-Nexora-Timestamp": str(ts), "X-Nexora-Signature": sign_pull(secret, ts)}
    try:
        async with httpx.AsyncClient(timeout=10.0, transport=transport, follow_redirects=False) as client:
            resp = await client.get(f"{api_url.rstrip('/')}{PULL_PATH}", headers=headers)
    except httpx.HTTPError as exc:
        raise CorePullError("NEXORA Core could not be reached") from exc
    if resp.status_code != 200:
        raise CorePullError(f"NEXORA Core answered HTTP {resp.status_code}")
    try:
        entitlements = resp.json()["entitlements"]
    except (ValueError, KeyError, TypeError) as exc:
        raise CorePullError("NEXORA Core sent an unexpected body") from exc
    # an entry we cannot tie to an organization would make that organization look unlisted, so the whole answer is refused
    if not isinstance(entitlements, list) or not all(isinstance(e, dict) and isinstance(e.get("org_id"), str) and e["org_id"] for e in entitlements):
        raise CorePullError("NEXORA Core sent an unexpected body")
    return entitlements


async def sync_once(transport: httpx.AsyncBaseTransport | None = None) -> dict[str, int] | None:
    """One pull. Never applies anything when Core cannot be read (a Core outage must not drop paid plans to Free)."""
    if not settings.NEXORA_SYNC_SECRET:
        return None
    started = int(time.time())
    try:
        entitlements = await fetch_core_plans(settings.NEXORA_SYNC_SECRET, settings.NEXORA_API_URL, now=started,
                                              transport=transport)
    except CorePullError as exc:
        log.warning("plan pull from NEXORA Core failed: %s", exc)
        return None
    async with SessionLocal() as s:
        counts = await apply_core_plan_list(s, entitlements, as_of=started)
        await s.commit()
    log.info("plan pull from NEXORA Core: %s", counts)
    return counts


async def sync_loop() -> None:
    while True:
        try:
            await sync_once()
        except Exception:  # noqa: BLE001 - the loop must survive anything; the next pass retries
            log.exception("plan pull from NEXORA Core crashed")
        await asyncio.sleep(max(5, settings.CORE_PLAN_SYNC_MINUTES) * 60)
