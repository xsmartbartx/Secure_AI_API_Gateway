import Link from 'next/link'
import { ReactNode } from 'react'
import { NexoraFooter, ProductBar } from './nexora-chrome'

// The NEXORA top bar with Gateway's own nav under it, as every product page on onenexora.com.
export function MarketingShell({ children }: Readonly<{ children: ReactNode }>) {
  return <>
    <ProductBar />
    <main id="main">{children}</main>
    {/* A named region, not a <footer>: the NEXORA footer below is the page's one contentinfo. */}
    <section aria-label="About Gateway" className="border-t border-border bg-surface">
      <div className="mx-auto flex max-w-marketing flex-wrap items-center justify-between gap-4 px-4 py-8 text-sm text-text-muted">
        <span>Gateway is in beta.</span>
        <nav aria-label="Gateway links" className="flex flex-wrap gap-5">
          <Link href="/data-handling">Data handling</Link><Link href="/terms">Terms</Link><Link href="/privacy">Privacy</Link>
        </nav>
      </div>
    </section>
    <NexoraFooter />
  </>
}

export const Section = ({ children, className = '' }: { children: ReactNode; className?: string }) =>
  <section className={`mx-auto max-w-marketing px-4 py-24 ${className}`}>{children}</section>
