'use client'
import Link from 'next/link'
import { useEffect, useState } from 'react'
import { Button, Card, Empty, ErrorState, PageHeader, Skeleton, Td, Th } from '@/components/ui'
import type { OwnerOrgRow, OwnerOverview } from '@/lib/api'
import { useApi } from '@/lib/use-fetch'

// The platform owner's view across every organization. The API answers 404 to anyone else, so this page shows them nothing.
export default function OwnerPage() {
  const overview = useApi<OwnerOverview>('/api/owner/overview')
  const [typed, setTyped] = useState('')
  const [q, setQ] = useState('')
  const [offset, setOffset] = useState(0)
  useEffect(() => { const t = setTimeout(() => { setQ(typed.trim()); setOffset(0) }, 300); return () => clearTimeout(t) }, [typed])
  const orgs = useApi<{ items: OwnerOrgRow[]; total: number; offset: number; limit: number }>(`/api/owner/orgs?${new URLSearchParams({ q, offset: String(offset) })}`)

  if (overview.error?.status === 404) return <Empty title="Not available" help="This page is only for the NEXORA platform owner." />
  const o = overview.data
  return <>
    <PageHeader title="All organizations" description="Read-only. Every view here is recorded in the owner audit trail." />
    <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {([['Organizations', o?.organizations], ['People', o?.people], ['Active API keys', o?.active_keys], ['Calls this month', o?.calls_this_month]] as const).map(([label, v]) =>
        <Card key={label} className="p-4"><p className="text-xs text-text-muted">{label}</p><p className="mt-1 text-2xl font-semibold tabular-nums">{v === undefined ? '…' : v.toLocaleString()}</p></Card>)}
    </div>
    {o && Object.keys(o.plans).length > 0 && <p className="mb-4 text-sm text-text-muted">Plans: {Object.entries(o.plans).map(([p, n]) => `${p} ${n}`).join(' · ')}</p>}
    <div className="mb-3"><label htmlFor="owner-q" className="sr-only">Search organizations</label>
      <input id="owner-q" type="search" value={typed} onChange={e => setTyped(e.target.value)} placeholder="Search by name, organization id or member email"
        className="h-10 w-full max-w-md rounded-md border border-border-input bg-bg px-3" /></div>
    <Card className="overflow-x-auto">
      {orgs.loading && !orgs.data && <div className="space-y-3 p-4">{[0, 1, 2].map(i => <Skeleton key={i} className="h-6" />)}</div>}
      {orgs.error && <ErrorState message={orgs.error.message} onRetry={orgs.reload} />}
      {orgs.data?.items.length === 0 && <Empty title={q ? 'No matching organizations' : 'No organizations yet'} help={q ? 'Try another search.' : 'Organizations appear the first time someone opens Gateway.'} />}
      {orgs.data && orgs.data.items.length > 0 && <table className="w-full text-sm">
        <thead className="border-b border-border"><tr><Th>Organization</Th><Th>Plan</Th><Th>Members</Th><Th>Calls this month</Th><Th>Created</Th></tr></thead>
        <tbody className="divide-y divide-border">{orgs.data.items.map(r => <tr key={r.id}>
          <Td className="max-w-72"><Link href={`/app/owner/${encodeURIComponent(r.id)}`} className="block truncate font-medium text-link">{r.name}</Link>
            {r.external_org_id && r.external_org_id !== r.name && <span className="block truncate font-mono text-xs text-text-muted">{r.external_org_id}</span>}</Td>
          <Td className="capitalize">{r.plan}</Td><Td className="tabular-nums">{r.members}</Td>
          <Td className="tabular-nums">{r.used_this_month.toLocaleString()} / {r.quota.toLocaleString()}</Td>
          <Td className="whitespace-nowrap text-text-muted">{r.created_at ? new Date(r.created_at).toLocaleDateString() : '–'}</Td>
        </tr>)}</tbody></table>}
    </Card>
    {orgs.data && orgs.data.total > orgs.data.limit && <div className="mt-4 flex items-center gap-3 text-sm">
      <Button size="sm" variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - orgs.data!.limit))}>Previous</Button>
      <span className="text-text-muted">{offset + 1}–{Math.min(offset + orgs.data.limit, orgs.data.total)} of {orgs.data.total}</span>
      <Button size="sm" variant="secondary" disabled={offset + orgs.data.limit >= orgs.data.total} onClick={() => setOffset(offset + orgs.data!.limit)}>Next</Button>
    </div>}
  </>
}
