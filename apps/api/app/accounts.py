import logging

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import (AlertSent, ApiKey, Member, Organization, Policy, ProviderConnection, RequestLog, SecurityEvent, Subscription, UsageDaily)
from app.logsafe import clean

log = logging.getLogger("gateway.accounts")


async def delete_org_data(s: AsyncSession, org_id: str) -> None:
    """Hard-delete everything stored for an organization. Explicit, ordered deletes: SQLite does not enforce ON DELETE CASCADE.
    The NEXORA subscription is not touched: it belongs to the NEXORA organization, which may use other products, and is
    managed in the NEXORA Console."""
    await s.execute(delete(SecurityEvent).where(SecurityEvent.org_id == org_id))
    await s.execute(delete(RequestLog).where(RequestLog.org_id == org_id))
    await s.execute(delete(UsageDaily).where(UsageDaily.org_id == org_id))
    await s.execute(delete(Policy).where(Policy.org_id == org_id))
    await s.execute(delete(AlertSent).where(AlertSent.org_id == org_id))
    await s.execute(delete(ProviderConnection).where(ProviderConnection.org_id == org_id))  # the customers' provider keys
    await s.execute(delete(ApiKey).where(ApiKey.org_id == org_id))
    await s.execute(delete(Subscription).where(Subscription.org_id == org_id))
    await s.execute(delete(Member).where(Member.org_id == org_id))
    await s.execute(delete(Organization).where(Organization.id == org_id))
    log.info("deleted organization %s", clean(org_id))


async def remove_user_everywhere(s: AsyncSession, external_user_id: str) -> int:
    """The account service deleted this user: drop their memberships; delete any org left with no members, and their personal workspace."""
    orgs = [m.org_id for m in (await s.execute(select(Member).where(Member.external_user_id == external_user_id))).scalars()]
    personal = (await s.execute(select(Organization.id).where(Organization.external_org_id == external_user_id))).scalars().all()
    await s.execute(delete(Member).where(Member.external_user_id == external_user_id))
    removed = 0
    for org_id in set(orgs) | set(personal):
        left = (await s.execute(select(Member.id).where(Member.org_id == org_id).limit(1))).first()
        if left is None or org_id in personal:
            await delete_org_data(s, org_id)
            removed += 1
    return removed
