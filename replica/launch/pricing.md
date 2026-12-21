# Pricing (read 2026-10-13)

## Public pricing of alternatives (from their own pages, fetched today)
| product | free tier | paid | fees | source |
| --- | --- | --- | --- | --- |
| Portkey | Developer: free, 10k recorded logs/mo, 3-day log retention; "not suitable for production" per the page | Production $49/mo, 100k logs/mo, 30-day retention; Enterprise custom | overage $9 per extra 100k | https://portkey.ai/pricing |
| Helicone | Hobby: 10,000 requests, 7-day retention | Pro $79/mo; Team $799/mo (SOC-2/HIPAA); Enterprise custom | usage-based above 10k | https://www.helicone.ai/pricing |
| Cloudflare AI Gateway | core features free on all plans | logs per Workers Logs pricing | 5% fee on unified-billing credits | https://developers.cloudflare.com/ai-gateway/reference/pricing/ |
| OpenRouter | Free plan | pay-as-you-go | 5.5% (Standard) / 8% (Business) fee on credits; BYOK free up to $25k/mo list inference, then 5% | https://openrouter.ai/pricing |
| **NEXORA Gateway (live)** | Free $0, **100 calls/mo** | Starter from $19/mo, **1,500 calls/mo** | none; you pay your provider directly | https://onenexora.com/products/gateway |

## What users said (feedback.md, thin: 5 items, 1 source)
Markup/fees on routers is the only price theme with evidence: 5% surcharge on OpenRouter and Cloudflare credits. No evidence in the sample on per-call limits.

## Assessment (honest)
- The live free tier (100 calls) is **100x smaller** than competitors' free tiers (10k logs/requests). Starter at 1,500 calls is below the competitors' free tiers. A developer evaluating Gateway will exhaust 100 calls in an afternoon of testing. This is the biggest adoption risk in the pricing, and it is a business decision, not a code one.
- Your advantages are real and should be the message: no markup on tokens, no credit top-up fee, hosted, hash-only logging.

## Decision (2026-12-21)
One price list, NEXORA's: Free 100 calls a month, Starter $19 / 1,500, Pro $59 / 12,000, Business $199 / 60,000, Scale $599 / 300,000. Plans are bought in the NEXORA Console, which sends them to the Gateway.
Prices and quotas are owned by the `gateway` catalog in NEXORA's `packages/billing`. This repository mirrors them in `apps/api/app/plans.py` (enforcement) and `apps/web/lib/plans.ts` (display).
