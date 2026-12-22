'use client'
import Link from 'next/link'
import { useState } from 'react'
import { Sidebar, SidebarMenu } from '@/components/dashboard-nav'
import { GlobalBar } from '@/components/nexora-chrome'
import { Button } from '@/components/ui'
import { useApi } from '@/lib/use-fetch'
import { api, apiDownload } from '@/lib/api'
import { AuthGate, useSession } from '@/lib/session'

export default function AppLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <AuthGate><AppShell>{children}</AppShell></AuthGate>
}

function AppShell({ children }: Readonly<{ children: React.ReactNode }>) {
  const session = useSession()
  const { data: me } = useApi<{ org: { name: string; plan: string }; member: { email: string; role: string; status: string }; usage?: { used: number; limit: number }; platform_owner?: boolean }>('/api/me')
  const nav = { owner: !!me?.platform_owner, plan: me?.org.plan }

  // nexora-app: the NEXORA Console's colours for everything signed in (globals.css). The theme switch is in the NEXORA bar.
  return <div className="nexora-app flex min-h-screen flex-col bg-bg text-text">
    <GlobalBar />
    <section aria-label="Gateway" className="sticky top-12 z-40 border-b border-border bg-bg">
      <div className="flex h-14 items-center gap-3 px-4 sm:px-6">
        <SidebarMenu {...nav} />
        <span className="font-semibold tracking-tight">Gateway</span>
        <span className="hidden h-5 w-px bg-border sm:block" />
        <span className="hidden min-w-0 truncate text-sm text-text-muted sm:block">{me?.org.name ?? ''}</span>
        <div className="ml-auto flex shrink-0 items-center gap-3">
          <span className="hidden text-xs text-text-muted md:block">{session.email || me?.member.email}</span>
          {process.env.NEXT_PUBLIC_DEV_AUTH !== '1' && <Button size="sm" variant="secondary" onClick={session.signOut}>Sign out</Button>}
        </div>
      </div>
    </section>
    <div className="flex flex-1">
      <Sidebar {...nav} />
      <main id="main" className="min-w-0 flex-1">
        <div className="mx-auto w-full max-w-6xl px-4 py-8 sm:px-6 lg:px-8">
          {me?.usage && <QuotaBanner used={me.usage.used} limit={me.usage.limit} />}
          {me?.member.status === 'suspended' ? <Suspended onSignOut={session.signOut} /> : children}
        </div>
      </main>
    </div>
  </div>
}

// A suspended member still gets to see why, take their own data, and leave.
function Suspended({ onSignOut }: Readonly<{ onSignOut: () => void }>) {
  const [err, setErr] = useState<string | null>(null)
  async function leave() {
    if (!confirm('Leave this organization? Your membership record is deleted.')) return
    try { await api('/api/me', { method: 'DELETE' }); onSignOut(); window.location.href = '/' } catch (e: any) { setErr(e.message) }
  }
  return <div className="mx-auto max-w-lg rounded-lg border border-border bg-surface-raised p-8 text-center shadow-card">
    <h1 className="text-xl font-semibold">Your access is suspended</h1>
    <p className="mt-2 text-text-muted">An owner of this organization suspended your access to Gateway. Ask them to restore it. You can still download your own data or leave the organization.</p>
    <div className="mt-6 flex flex-wrap justify-center gap-3">
      <button className="h-10 rounded-md border border-border-input px-4 text-sm font-semibold hover:bg-surface" onClick={() => apiDownload('/api/me/export', 'my-gateway-data.json').catch(e => setErr(e.message))}>Download my data</button>
      <button className="h-10 rounded-md border border-border-input px-4 text-sm font-semibold hover:bg-surface" onClick={leave}>Leave organization</button>
      <button className="h-10 rounded-md px-4 text-sm font-semibold hover:bg-surface" onClick={onSignOut}>Sign out</button>
    </div>
    {err && <p role="alert" className="mt-4 text-sm text-danger">{err}</p>}
  </div>
}

// Warns before calls start failing, and says so plainly once they do.
function QuotaBanner({ used, limit }: Readonly<{ used: number; limit: number }>) {
  if (limit <= 0 || used * 100 < limit * 80) return null
  const reached = used >= limit
  return <output className={`mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 text-sm ${reached ? 'border-danger bg-danger-subtle text-danger' : 'border-warning bg-warning-subtle text-warning'}`}>
    <span>{reached ? `You have used all ${limit.toLocaleString()} calls this month. New calls are rejected until the month resets (UTC) or you upgrade.` : `You have used ${used.toLocaleString()} of ${limit.toLocaleString()} calls this month.`}</span>
    <Link href="/app/billing" className="font-semibold underline">{reached ? 'Upgrade your plan' : 'See your plan'}</Link>
  </output>
}
