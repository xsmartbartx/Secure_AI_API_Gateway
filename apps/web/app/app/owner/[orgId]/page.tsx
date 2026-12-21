'use client'
import Link from 'next/link'
import { useParams } from 'next/navigation'
import { Card, Empty, ErrorState, PageHeader, Skeleton, Td, Th } from '@/components/ui'
import type { OwnerOrg } from '@/lib/api'
import { useApi } from '@/lib/use-fetch'

const date = (v: string | null) => (v ? new Date(v).toLocaleDateString() : '–')

export default function OwnerOrgPage() {
  const { orgId } = useParams<{ orgId: string }>()
  const { data, error, loading, reload } = useApi<OwnerOrg>(`/api/owner/orgs/${encodeURIComponent(orgId)}`)
  const back = <Link href="/app/owner" className="text-sm font-semibold text-link">← All organizations</Link>

  if (loading && !data) return <div className="space-y-3">{[0, 1, 2].map(i => <Skeleton key={i} className="h-8" />)}</div>
  if (error?.status === 404) return <>{back}<Empty title="Not found" help="This organization does not exist, or this page is not available to you." /></>
  if (error || !data) return <ErrorState message={error?.message ?? 'Could not load this organization.'} onRetry={reload} />
  const { org, subscription: sub, usage_30d: u } = data
  return <>
    <div className="mb-4">{back}</div>
    <PageHeader title={org.name} description={`Read-only · ${org.external_org_id ?? org.id} · created ${date(org.created_at)}`} />
    <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {([['Plan', `${org.plan.charAt(0).toUpperCase()}${org.plan.slice(1)}${sub ? ` (${sub.status})` : ''}`], ['Calls this month', `${data.used_this_month.toLocaleString()} / ${org.quota.toLocaleString()}`],
        ['Calls, last 30 days', `${u.calls.toLocaleString()} · ${u.blocked.toLocaleString()} blocked`], ['Tokens, last 30 days', (u.tokens_in + u.tokens_out).toLocaleString()]] as const).map(([label, v]) =>
        <Card key={label} className="p-4"><p className="text-xs text-text-muted">{label}</p><p className="mt-1 font-semibold tabular-nums">{v}</p></Card>)}
    </div>
    {sub?.current_period_end && <p className="mb-6 text-sm text-text-muted">Current billing period ends {date(sub.current_period_end)}.</p>}

    <h2 className="mb-2 font-semibold">Members</h2>
    <Card className="mb-6 overflow-x-auto"><table className="w-full text-sm">
      <thead className="border-b border-border"><tr><Th>Email</Th><Th>Role</Th><Th>Access</Th><Th>Joined</Th></tr></thead>
      <tbody className="divide-y divide-border">{data.members.map(m => <tr key={m.email}>
        <Td className="max-w-64 truncate">{m.email}</Td><Td className="capitalize">{m.role}</Td>
        <Td>{m.status === 'active' ? 'Active' : <span className="text-danger">Suspended</span>}</Td><Td className="text-text-muted">{date(m.created_at)}</Td></tr>)}</tbody></table></Card>

    <h2 className="mb-2 font-semibold">API keys</h2>
    <Card className="mb-6 overflow-x-auto">{data.keys.length === 0 ? <p className="p-4 text-sm text-text-muted">No keys.</p> : <table className="w-full text-sm">
      <thead className="border-b border-border"><tr><Th>Name</Th><Th>Key</Th><Th>Rate limit</Th><Th>Last used</Th><Th>State</Th></tr></thead>
      <tbody className="divide-y divide-border">{data.keys.map(k => <tr key={k.hint + k.created_at}>
        <Td className="max-w-48 truncate">{k.name}</Td><Td className="font-mono text-xs">{k.hint}</Td><Td>{k.rpm_limit}/min</Td>
        <Td className="text-text-muted">{date(k.last_used_at)}</Td><Td>{k.revoked ? <span className="text-text-muted">Revoked</span> : 'Active'}</Td></tr>)}</tbody></table>}</Card>

    <h2 className="mb-2 font-semibold">Providers</h2>
    <Card className="overflow-x-auto">{data.providers.length === 0 ? <p className="p-4 text-sm text-text-muted">No provider keys connected.</p> : <table className="w-full text-sm">
      <thead className="border-b border-border"><tr><Th>Provider</Th><Th>Label</Th><Th>Status</Th><Th>Default</Th></tr></thead>
      <tbody className="divide-y divide-border">{data.providers.map(p => <tr key={p.provider + p.label}>
        <Td className="capitalize">{p.provider}</Td><Td>{p.label}</Td><Td className="capitalize">{p.status}</Td><Td>{p.is_default ? 'Yes' : ''}</Td></tr>)}</tbody></table>}</Card>
  </>
}
