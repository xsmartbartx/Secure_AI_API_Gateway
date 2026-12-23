import type { Metadata } from 'next'
import Link from 'next/link'
import { MarketingShell, Section } from '@/components/marketing'

export const metadata: Metadata = { title: 'Data handling' }

const rows = [
  ['Gateway API keys', 'A SHA-256 hash, the first characters of the key, and the last four. The full key is shown once at creation.', 'Until you revoke the key'],
  ['Prompts and responses', 'Not stored. A hash of the prompt is kept so repeated requests can be recognized.', 'Prompt text is never written'],
  ['Request log', 'Time, model, provider, token counts, latency, status, decision, request ID.', 'Free 7 days, Starter 30, Pro and Business 90, Scale 365; deleted within a day after that'],
  ['Daily usage counts', 'Calls, blocked, errors and token counts per day, key and model. No content, no prompts.', 'Until you delete the organization'],
  ['Detection findings', 'If you turn on sensitive-data or prompt-injection checks, each finding is recorded as a kind and a count (for example "payment card number x1"). The text that matched is never stored. In mask mode the provider receives placeholders instead of the data.', 'With the request log: free 7 days, Starter 30'],
  ['Provider keys you add', 'Checked with the provider, then encrypted at rest (AES-256-GCM). Never returned by the API or shown again, only the last four characters. Without one, calls use the shared key NEXORA configures.', 'Until you remove the key or delete the organization'],
  ['Account and organization', 'Managed by NEXORA account. Gateway stores an organization ID, member roles and, when your account provides it, the email of each member.', 'Until the organization or the account is deleted'],
  ['Billing records', 'Held by NEXORA, where plans are bought (console.onenexora.com), and its payment provider (Stripe). Gateway keeps the plan, when its paid period ends and whether it is complimentary. An organization that paid in Gateway before plans moved to NEXORA also keeps its Stripe reference IDs here.', 'As required by accounting law'],
]
export default function DataHandling() {
  return <MarketingShell><Section>
    <h1 className="max-w-3xl text-[40px] font-bold leading-[44px] tracking-tight">Data handling</h1>
    <p className="mt-4 max-w-prose text-text-muted">What Gateway stores, in plain words. Your prompts do pass through our servers on their way to your model provider; we do not keep them. The provider's own retention rules still apply to what they receive.</p>
    <div className="mt-12 overflow-x-auto rounded-lg border border-border">
      <table className="w-full text-sm"><thead className="border-b border-border bg-surface"><tr>{['Data', 'What we keep', 'How long'].map(h => <th key={h} scope="col" className="px-4 py-3 text-left font-semibold">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-border">{rows.map(r => <tr key={r[0]}><td className="px-4 py-3 font-medium">{r[0]}</td><td className="px-4 py-3 text-text-muted">{r[1]}</td><td className="px-4 py-3 text-text-muted">{r[2]}</td></tr>)}</tbody></table>
    </div>
    <h2 className="mt-12 text-[28px] font-semibold leading-[34px]">Your data, on request</h2>
    <p className="mt-2 max-w-prose text-text-muted">Admins can download everything Gateway stores about the organization as JSON from Settings, and any member can download their own record. No support ticket needed.</p>
    <h2 className="mt-12 text-[28px] font-semibold leading-[34px]">Deleting your data</h2>
    <p className="mt-2 max-w-prose text-text-muted">An owner can delete the organization from Settings. That removes keys, logs, usage counts and members. A paid plan belongs to the NEXORA organization and is cancelled in the NEXORA Console. If your NEXORA account or organization is deleted, Gateway removes the matching data automatically.</p>
    <h2 className="mt-12 text-[28px] font-semibold leading-[34px]">Processors</h2>
    <p className="mt-2 max-w-prose text-text-muted">Oracle Cloud Infrastructure hosts the servers and the database in Frankfurt, Germany. Clerk handles sign-in, Stripe handles payments, and Anthropic or OpenAI receives the calls you send to it. The <Link className="underline" href="/privacy">Privacy page</Link> has the full list.</p>
  </Section></MarketingShell>
}
