/** The plans NEXORA sells for Gateway, as on onenexora.com/pricing. The API enforces them (apps/api/app/plans.py). */
export const PAID_PLANS = [
  { name: 'Starter', price: '$19', calls: '1,500', note: 'For a small production workload.' },
  { name: 'Pro', price: '$59', calls: '12,000', note: 'For one team in production.' },
  { name: 'Business', price: '$199', calls: '60,000', note: 'For several apps and teams.' },
  { name: 'Scale', price: '$599', calls: '300,000', note: 'For high-volume workloads.' },
]
