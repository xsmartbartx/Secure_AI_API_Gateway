import type { Metadata } from 'next'
import { MarketingShell, Section } from '@/components/marketing'

export const metadata: Metadata = { title: 'Terms' }

export default function Page() {
  return <MarketingShell><Section>
    <h1 className="text-[40px] font-bold leading-[44px]">Terms</h1>
    <p className="mt-4 max-w-prose text-text-muted">Draft. Not yet reviewed by a lawyer.</p>
    <p className="mt-4 max-w-prose text-text-muted">The <a className="underline" href="https://onenexora.com/legal/terms">NEXORA Terms of Service</a> apply to Gateway, including plans, cancellation, refunds and liability. Gateway is in beta. Its checks are heuristics: they miss some cases and can flag harmless text, so do not rely on them as your only protection. Questions: <a className="underline" href="mailto:legal@onenexora.com">legal@onenexora.com</a>.</p>
  </Section></MarketingShell>
}
