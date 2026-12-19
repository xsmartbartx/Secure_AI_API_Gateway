'use client'
import { Card, Meter, PageHeader, Skeleton } from '@/components/ui'
import { useApi } from '@/lib/use-fetch'
import type { Overview } from '@/lib/api'

type BillingState = { plan: string; quota: number; renews: string | null; complimentary: boolean; manage_url: string }

const PLANS = [
  { name: 'Starter', price: '$19', calls: '1,500' },
  { name: 'Pro', price: '$59', calls: '12,000' },
  { name: 'Business', price: '$199', calls: '60,000' },
  { name: 'Scale', price: '$599', calls: '300,000' },
]

export default function Billing() {
  const bill = useApi<BillingState>('/api/billing')
  const ov = useApi<Overview>('/api/overview?days=30')
  const used = ov.data?.quota.used ?? 0, limit = bill.data?.quota ?? 0
  const pct = limit ? Math.min(100, Math.round((used / limit) * 100)) : 0
  const paid = bill.data && bill.data.plan !== 'free'
  return <>
    <PageHeader title="Billing" description="Your plan and this month's usage. Plans for every NEXORA product are bought in the NEXORA Console." />
    <div className="grid gap-6 lg:grid-cols-2">
      <Card className="p-6">
        <p className="text-xs font-medium text-text-muted">Current plan</p>
        {bill.loading ? <Skeleton className="mt-2 h-7 w-24" /> : <p className="mt-1 text-[28px] font-semibold capitalize leading-[34px]">{bill.data?.plan}</p>}
        {bill.data?.complimentary && <p className="mt-1 text-sm text-text-muted">Complimentary</p>}
        {bill.data?.renews && <p className="mt-1 text-sm text-text-muted">Renews {new Date(bill.data.renews).toLocaleDateString()}</p>}
        <div className="mt-6"><div className="flex justify-between text-sm"><span>Calls this month</span><span>{used} / {limit}</span></div>
          <Meter pct={pct} label="Monthly quota used" className="mt-2 h-2" />
          {pct >= 80 && <p className="mt-2 text-sm text-warning">You have used {pct}% of this month&apos;s calls.</p>}</div>
      </Card>
      <Card className="p-6">
        <h2 className="font-semibold">Plans</h2>
        <ul className="mt-3 space-y-1 text-sm">
          {PLANS.map((p) => <li key={p.name} className="flex justify-between"><span>{p.name} · {p.price} / month</span><span className="text-text-muted">{p.calls} calls</span></li>)}
        </ul>
        {bill.data && <a className="mt-6 inline-flex h-9 items-center rounded-md bg-accent px-4 text-sm font-medium text-on-accent shadow-sm hover:bg-accent-hover" href={bill.data.manage_url} target="_blank" rel="noopener noreferrer">
          {paid ? 'Manage plan in NEXORA' : 'Upgrade in NEXORA'}</a>}
        <p className="mt-3 text-xs text-text-muted">Plan changes, cards and invoices live in your NEXORA organization. A new plan reaches the Gateway within a minute.</p>
      </Card>
    </div>
  </>
}
