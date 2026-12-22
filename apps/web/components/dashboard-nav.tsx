'use client'
import { Activity, BarChart3, Building2, CreditCard, KeyRound, LayoutDashboard, ListTree, Menu, Plug, ScrollText, Settings, ShieldAlert, Users, X } from 'lucide-react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useEffect, useRef } from 'react'

const GROUPS = [
  { title: null, items: [
    { href: '/app', label: 'Overview', icon: LayoutDashboard },
    { href: '/app/playground', label: 'Playground', icon: Activity },
    { href: '/app/keys', label: 'API keys', icon: KeyRound },
    { href: '/app/logs', label: 'Logs', icon: ScrollText },
    { href: '/app/usage', label: 'Usage', icon: BarChart3 },
    { href: '/app/security', label: 'Security', icon: ShieldAlert },
  ] },
  { title: 'Configure', items: [
    { href: '/app/providers', label: 'Providers', icon: Plug },
    { href: '/app/policies', label: 'Policies', icon: ListTree },
  ] },
  { title: 'Organization', items: [
    { href: '/app/team', label: 'Team', icon: Users },
    { href: '/app/billing', label: 'Billing', icon: CreditCard },
    { href: '/app/settings', label: 'Settings', icon: Settings },
  ] },
]
// Shown only when /api/me says the signed-in person is the platform owner.
const OWNER_GROUP = { title: 'Platform owner', items: [{ href: '/app/owner', label: 'All organizations', icon: Building2 }] }

type NavProps = Readonly<{ owner: boolean; plan?: string; onNavigate?: () => void }>

function DashboardNav({ owner, plan, onNavigate }: NavProps) {
  const path = usePathname()
  // /app is the start of every other path, so only the exact page counts for it.
  const isCurrent = (href: string) => path === href || (href !== '/app' && path.startsWith(`${href}/`))
  return <nav aria-label="Dashboard" className="flex flex-col gap-6">
    {(owner ? [...GROUPS, OWNER_GROUP] : GROUPS).map(g => <div key={g.title ?? ''}>
      {g.title && <p className="px-3 pb-1.5 text-xs font-medium text-text-muted">{g.title}</p>}
      <ul className="space-y-0.5">{g.items.map(n => { const active = isCurrent(n.href); return <li key={n.href}>
        <Link href={n.href} onClick={onNavigate} aria-current={active ? 'page' : undefined}
          className={`flex h-9 items-center gap-3 rounded-md px-3 text-sm font-medium transition-colors motion-reduce:transition-none ${active ? 'bg-accent-subtle text-link' : 'text-text-muted hover:bg-surface hover:text-text'}`}>
          <n.icon size={18} strokeWidth={1.6} aria-hidden />{n.label}</Link></li> })}</ul>
    </div>)}
    <p className="px-3 text-xs text-text-muted">Plan: <span className="capitalize">{plan ?? '…'}</span></p>
  </nav>
}

/** The nav down the left side, from `lg` up. It stays put under the two bars while the page scrolls. */
export function Sidebar(props: Omit<NavProps, 'onNavigate'>) {
  return <aside aria-label="Sidebar" className="hidden w-60 shrink-0 border-r border-border lg:block">
    <div className="sticky top-26 max-h-[calc(100vh-6.5rem)] overflow-y-auto px-3 py-6"><DashboardNav {...props} /></div>
  </aside>
}

/** The same nav below `lg`. A native modal dialog: the browser keeps focus inside, closes it on Escape and returns focus. */
export function SidebarMenu(props: Omit<NavProps, 'onNavigate'>) {
  const dialog = useRef<HTMLDialogElement>(null)
  const close = () => dialog.current?.close()

  // Widening the window past `lg` shows the sidebar; a menu left open would sit on top of it.
  useEffect(() => {
    const wide = window.matchMedia('(min-width: 64rem)')
    const onChange = () => { if (wide.matches) dialog.current?.close() }
    wide.addEventListener('change', onChange)
    return () => wide.removeEventListener('change', onChange)
  }, [])

  return <>
    <button type="button" aria-label="Open menu" aria-haspopup="dialog" onClick={() => dialog.current?.showModal()}
      className="grid size-9 shrink-0 place-items-center rounded-md border border-border text-text-muted hover:bg-surface hover:text-text lg:hidden"><Menu size={16} aria-hidden /></button>
    <dialog ref={dialog} aria-label="Menu" className="m-0 h-dvh max-h-none w-screen max-w-none bg-transparent p-0 text-text backdrop:bg-black/40">
      {/* Everything beside the panel closes the menu. Keyboards have Escape and the button below. */}
      <button type="button" tabIndex={-1} aria-hidden="true" className="absolute inset-0 cursor-default" onClick={close} />
      <div className="relative flex h-full w-72 max-w-[85vw] flex-col overflow-y-auto border-r border-border bg-bg px-3 py-4">
        <button type="button" aria-label="Close menu" onClick={close}
          className="mb-4 grid size-9 shrink-0 place-items-center self-end rounded-md text-text-muted hover:bg-surface hover:text-text"><X size={16} aria-hidden /></button>
        <DashboardNav {...props} onNavigate={close} />
      </div>
    </dialog>
  </>
}
