"""The platform owner's read-only view across every organization. Only the NEXORA user ids pinned in NEXORA_OWNER_USER_IDS
reach it (everyone else gets a 404), and every read is written to owner_audit_events. Nothing here changes customer data
or reveals secrets: API keys show only their prefix and last four characters, provider keys only their label."""
import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import ApiKey, Member, Organization, OwnerAuditEvent, ProviderConnection, RequestLog, Subscription, UsageDaily, get_session
from app.deps import platform_owner
from app.errors import GatewayError
from app.usage import billable_this_month, usage_rows, utc_midnight

router = APIRouter(prefix="/api/owner")
PAGE = 50


async def _record(s: AsyncSession, owner: str, subject: str, org_id: str | None = None) -> None:
    s.add(OwnerAuditEvent(external_user_id=owner, action="owner.viewed", subject=subject, org_id=org_id))
    await s.commit()


def _iso(v: dt.datetime | None) -> str | None:
    return v.isoformat() if v else None


@router.get("/me")
async def me(owner: str = Depends(platform_owner)):
    """Lets the dashboard decide whether to show the owner link. Not audited: it reads no customer data."""
    return {"owner": True, "user_id": owner}


@router.get("/overview")
async def overview(owner: str = Depends(platform_owner), s: AsyncSession = Depends(get_session)):
    first = dt.datetime.now(dt.timezone.utc).date().replace(day=1)
    orgs = (await s.execute(select(func.count()).select_from(Organization))).scalar_one()
    people = (await s.execute(select(func.count(func.distinct(Member.external_user_id))))).scalar_one()
    keys = (await s.execute(select(func.count()).select_from(ApiKey).where(ApiKey.revoked_at.is_(None)))).scalar_one()
    live = (await s.execute(select(func.count()).select_from(RequestLog).where(RequestLog.ts >= utc_midnight(first)))).scalar_one()
    rolled = (await s.execute(select(func.coalesce(func.sum(UsageDaily.calls), 0)).where(UsageDaily.day >= first))).scalar_one()
    plans = dict((await s.execute(select(Organization.plan, func.count()).group_by(Organization.plan))).all())
    await _record(s, owner, "overview")
    return {"organizations": orgs, "people": people, "active_keys": keys, "calls_this_month": int(live) + int(rolled),
            "plans": {k: int(v) for k, v in plans.items()}}


@router.get("/orgs")
async def orgs(q: str = Query("", max_length=200), offset: int = Query(0, ge=0), owner: str = Depends(platform_owner),
               s: AsyncSession = Depends(get_session)):
    """Organizations, newest first. q matches the name, the account's organization id, or a member's email."""
    query = select(Organization)
    if q.strip():
        like = f"%{q.strip().lower()}%"
        by_member = select(Member.org_id).where(func.lower(Member.email).like(like))
        query = query.where(or_(func.lower(Organization.name).like(like), func.lower(Organization.external_org_id).like(like),
                                Organization.id.in_(by_member)))
    total = (await s.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    page = (await s.execute(query.order_by(Organization.created_at.desc(), Organization.id).offset(offset).limit(PAGE))).scalars().all()
    ids = [o.id for o in page]
    members = dict((await s.execute(select(Member.org_id, func.count()).where(Member.org_id.in_(ids)).group_by(Member.org_id))).all()) if ids else {}
    items = [{"id": o.id, "name": o.name, "external_org_id": o.external_org_id, "plan": o.plan, "quota": o.monthly_call_quota,
              "members": int(members.get(o.id, 0)), "used_this_month": await billable_this_month(o.id, s=s),
              "created_at": _iso(o.created_at)} for o in page]
    await _record(s, owner, f"orgs q={q.strip()[:100]!r} offset={offset}")
    return {"items": items, "total": total, "offset": offset, "limit": PAGE}


@router.get("/orgs/{org_id}")
async def org(org_id: str, owner: str = Depends(platform_owner), s: AsyncSession = Depends(get_session)):
    o = await s.get(Organization, org_id)
    if o is None:
        raise GatewayError(404, "not_found", "That organization does not exist.")
    today = dt.datetime.now(dt.timezone.utc).date()
    usage = await usage_rows(s, o.id, today - dt.timedelta(days=29), today, "day")
    members = (await s.execute(select(Member).where(Member.org_id == o.id).order_by(Member.created_at))).scalars().all()
    keys = (await s.execute(select(ApiKey).where(ApiKey.org_id == o.id).order_by(ApiKey.created_at.desc()))).scalars().all()
    providers = (await s.execute(select(ProviderConnection).where(ProviderConnection.org_id == o.id))).scalars().all()
    sub = await s.get(Subscription, o.id)
    await _record(s, owner, "org", o.id)
    return {
        "org": {"id": o.id, "name": o.name, "external_org_id": o.external_org_id, "plan": o.plan, "quota": o.monthly_call_quota,
                "created_at": _iso(o.created_at)},
        "subscription": {"plan": sub.plan, "status": sub.status, "current_period_end": _iso(sub.current_period_end)} if sub else None,
        "usage_30d": {f: sum(v[f] for v in usage.values()) for f in ("calls", "blocked", "errors", "tokens_in", "tokens_out")},
        "used_this_month": await billable_this_month(o.id, s=s),
        "members": [{"email": m.email, "role": m.role, "status": m.status, "created_at": _iso(m.created_at)} for m in members],
        "keys": [{"name": k.name, "hint": f"{k.prefix}…{k.last4}", "rpm_limit": k.rpm_limit, "last_used_at": _iso(k.last_used_at),
                  "revoked": k.revoked_at is not None, "created_at": _iso(k.created_at)} for k in keys],
        "providers": [{"provider": p.provider, "label": p.label, "status": p.status, "is_default": p.is_default} for p in providers],
    }
