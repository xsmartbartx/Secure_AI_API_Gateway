"""Billing state for the dashboard, and the endpoint NEXORA Core pushes plans to.

The Gateway sells nothing itself: plans are bought in the NEXORA Console (`NEXORA_CONSOLE_URL/billing`), and Core
tells the Gateway the result (`app.core_plans`)."""

import json

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core_plans import apply_core_plan, valid, verify
from app.db import CorePlan, get_session
from app.deps import Principal, require
from app.errors import GatewayError

router = APIRouter()

MAX_BODY = 1024


@router.get("/api/billing")
async def billing_state(p: Principal = Depends(require("viewer")), s: AsyncSession = Depends(get_session)):
    row = await s.get(CorePlan, p.org.external_org_id) if p.org.external_org_id else None
    return {"plan": p.org.plan, "quota": p.org.monthly_call_quota,
            "renews": row.current_period_end if row and row.plan != "free" else None,
            "complimentary": bool(row and row.complimentary),
            "manage_url": f"{settings.NEXORA_CONSOLE_URL.rstrip('/')}/billing"}


async def _small_body(request: Request) -> bytes | None:
    """The body, or None once it exceeds MAX_BODY: an unsigned caller must not make us buffer more than that."""
    body = b""
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY:
            return None
        body += chunk
    return body


@router.post("/internal/org-plan", include_in_schema=False)
async def core_org_plan(request: Request, s: AsyncSession = Depends(get_session)):
    """Signed by NEXORA Core, not a user session. 404 until NEXORA_SYNC_SECRET is set. Idempotent."""
    secret = settings.NEXORA_SYNC_SECRET
    if not secret:
        raise GatewayError(404, "not_found", "Not found.")
    body = await _small_body(request)
    if body is None or not verify(secret, request.headers.get("x-nexora-timestamp"),
                                  request.headers.get("x-nexora-signature"), body):
        raise GatewayError(401, "bad_signature", "Invalid signature.")
    try:
        doc = json.loads(body)
        org_id, plan_id = doc["clerk_org_id"], doc["plan_id"]
        as_of, end, comp = doc.get("as_of"), doc.get("current_period_end"), doc.get("complimentary", False)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise GatewayError(400, "invalid_payload", "Invalid payload.") from None
    if not valid(org_id, plan_id, as_of, end, comp):
        raise GatewayError(400, "invalid_payload", "Invalid payload.")
    status = await apply_core_plan(s, org_id, plan_id, as_of=as_of, current_period_end=end, complimentary=comp)
    await s.commit()
    return {"status": status}
