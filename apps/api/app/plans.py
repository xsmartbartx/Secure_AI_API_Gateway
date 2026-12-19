"""Gateway plans. They are sold in the NEXORA Console only (NEXORA ADR-0021): NEXORA Core owns the Stripe
subscription and tells the Gateway which plan an organization has (`app.core_plans`). The ids and monthly call
quotas match the `gateway` catalog in NEXORA's `packages/billing`."""

PLAN_QUOTA = {"free": 100, "starter": 1500, "pro": 12000, "business": 60000, "scale": 300000}
RETENTION_DAYS = {"free": 7, "starter": 30, "pro": 90, "business": 90, "scale": 365}
PLANS = frozenset(PLAN_QUOTA)


def quota_for(plan: str) -> int:
    return PLAN_QUOTA.get(plan, PLAN_QUOTA["free"])
