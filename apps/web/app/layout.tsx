import './globals.css'
import type { Metadata } from 'next'
import { NexoraHead } from '@/components/nexora-chrome'

export const metadata: Metadata = {
  metadataBase: new URL('https://gateway.onenexora.com'),
  title: { default: 'NEXORA Gateway', template: '%s · NEXORA Gateway' },
  description: 'One governed entry point for every model call your organization makes.',
}

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  // The NEXORA theme script sets data-nx-theme on <html> before React hydrates.
  return <html lang="en" suppressHydrationWarning><head><NexoraHead /></head><body>{children}</body></html>
}
