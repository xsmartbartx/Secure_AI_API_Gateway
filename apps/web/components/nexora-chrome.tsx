import type { HTMLAttributes } from "react";

/*
 * The NEXORA top bar and footer, shared with onenexora.com: public/nexora-chrome/ is a copy of
 * the vendored chrome that the NEXORA repository builds (npm run vendor -w @nexora/chrome; see
 * its README). Do not edit those files; copy a new build over them.
 *
 * The elements render their own content in the browser, so React owns only the empty element:
 * `dangerouslySetInnerHTML` keeps React from hydrating (and removing) what the element renders.
 */

type ChromeElementProps = HTMLAttributes<HTMLElement> &
  Record<`${string}-${string}` | "product" | "sections", string | undefined>;

declare module "react" {
  namespace JSX {
    interface IntrinsicElements {
      "nexora-bar": Partial<ChromeElementProps>;
      "nexora-footer": Partial<ChromeElementProps>;
    }
  }
}

const EMPTY = { __html: "" };

// A site and an app on one origin, so no saved choice follows the device (ADR-0020).
const FALLBACK = "system";

/** In <head>: the theme script first (sets data-nx-theme before paint), the CSS, the elements. */
export function NexoraHead() {
  return (
    <>
      {/* Blocking on purpose, like next-themes: the theme must be set before the first paint. */}
      <script src="/nexora-chrome/nexora-theme-system.js" />
      <link rel="stylesheet" href="/nexora-chrome/nexora-chrome.css" />
      <script src="/nexora-chrome/nexora-chrome.js" defer />
    </>
  );
}

const SECTIONS = JSON.stringify([
  { label: "Security", href: "/security" },
  { label: "Pricing", href: "/pricing" },
  { label: "Docs", href: "https://docs.onenexora.com/products" },
]);

/** The NEXORA bar with Gateway's own nav under it: the marketing pages. */
export function ProductBar() {
  return (
    <nexora-bar
      product="Gateway"
      product-href="/"
      sections={SECTIONS}
      open-label="Open Gateway"
      open-href="/app"
      theme-fallback={FALLBACK}
      dangerouslySetInnerHTML={EMPTY}
      suppressHydrationWarning
    />
  );
}

/** The NEXORA bar alone, above the dashboard, which has its own nav. */
export function GlobalBar() {
  return <nexora-bar theme-fallback={FALLBACK} dangerouslySetInnerHTML={EMPTY} suppressHydrationWarning />;
}

export function NexoraFooter() {
  return <nexora-footer theme-fallback={FALLBACK} dangerouslySetInnerHTML={EMPTY} suppressHydrationWarning />;
}
