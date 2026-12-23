import type { Metadata } from 'next'
import Link from 'next/link'
import { MarketingShell, Section } from '@/components/marketing'

export const metadata: Metadata = { title: 'Privacy' }

const h2 = 'mt-12 text-[28px] font-semibold leading-[34px]'
const p = 'mt-2 max-w-prose text-text-muted'

const processors = [
  'Oracle Cloud Infrastructure: servers and database, in Frankfurt, Germany',
  'Clerk: sign-in and organization membership',
  'Stripe: payments for plans bought in the NEXORA Console',
  'Anthropic or OpenAI: the content of the calls you send to them',
  'Resend: if quota alerts by email are turned on, the recipient address and the message',
]

export default function Page() {
  return <MarketingShell><Section>
    <h1 className="text-[40px] font-bold leading-[44px]">Privacy</h1>
    <p className="mt-4 max-w-prose text-text-muted">Draft. Not yet reviewed by a lawyer.</p>
    <p className="mt-4 max-w-prose text-text-muted">Gateway is part of the NEXORA platform. The <a className="underline" href="https://onenexora.com/legal/privacy">NEXORA Privacy Policy</a> says who runs the service and what your rights are, and it applies here too. This page adds what is specific to Gateway.</p>
    <h2 className={h2}>What we keep</h2>
    <p className={p}>Gateway stores your organization's ID, member roles and, when your account provides it, each member's email; your Gateway keys as hashes; the provider keys you add, encrypted; request logs without prompts or responses; and daily usage counts. When a check finds something, we record its kind and a count, never the text that matched. The <Link className="underline" href="/data-handling">Data handling page</Link> lists each item and how long it is kept.</p>
    <h2 className={h2}>What we pass on</h2>
    <p className={p}>Your prompts go through our servers to the model provider that handles the call, Anthropic or OpenAI. We do not keep them. The provider's own terms and retention apply to what it receives.</p>
    <h2 className={h2}>Who processes it</h2>
    <ul className="mt-2 max-w-prose list-disc space-y-1 pl-5 text-text-muted">{processors.map(t => <li key={t}>{t}</li>)}</ul>
    <p className="mt-4 max-w-prose text-text-muted">Clerk, Stripe, Resend, Anthropic and OpenAI are based in the United States, so what they receive may be processed outside the European Economic Area.</p>
    <h2 className={h2}>Deleting your data</h2>
    <p className={p}>An owner can delete the organization in Settings, which removes its keys, logs, usage counts and members. Backups may keep copies for about 30 days after that. For other requests write to <a className="underline" href="mailto:legal@onenexora.com">legal@onenexora.com</a>.</p>
  </Section></MarketingShell>
}
