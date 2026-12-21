"""Gateway plans. They are sold in the NEXORA Console only (NEXORA ADR-0021): NEXORA Core owns the Stripe
subscription and tells the Gateway which plan an organization has (`app.core_plans`). The ids and monthly call
quotas match the `gateway` catalog in NEXORA's `packages/billing`. The Free quota is `FREE_MONTHLY_QUOTA`."""

from app.config import settings

PAID_QUOTA = {"starter": 1500, "pro": 12000, "business": 60000, "scale": 300000}
RETENTION_DAYS = {"free": 7, "starter": 30, "pro": 90, "business": 90, "scale": 365}
PLANS = frozenset(PAID_QUOTA) | {"free"}


def quota_for(plan: str) -> int:
    return PAID_QUOTA.get(plan, settings.FREE_MONTHLY_QUOTA)
