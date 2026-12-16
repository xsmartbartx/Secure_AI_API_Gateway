# NEXORA chrome (vendored)

Built from @nexora/chrome by `npm run vendor -w @nexora/chrome` in the NEXORA repository
(ADR-0018). Copy this folder as a whole; do not edit it, rebuild instead.

In every page, with the folder served at /nexora-chrome/:

    <head>
      <script src="/nexora-chrome/nexora-theme.js"></script>   <!-- first in <head>, not deferred -->
      <link rel="stylesheet" href="/nexora-chrome/nexora-chrome.css">
      <script src="/nexora-chrome/nexora-chrome.js" defer></script>
    </head>
    <body>
      <nexora-bar product="Vigilo" product-href="/" open-label="Open Vigilo" open-href="/dashboard"
        sections='[{"label":"Pricing","href":"/pricing"},{"label":"Docs","href":"/docs"}]'></nexora-bar>
      <main id="main">...</main>
      <nexora-footer></nexora-footer>
    </body>

- Leave out nexora-theme.js while the page's own content has no dark styles: the chrome then stays
  light and shows no theme switch. With it, the bar and footer follow the visitor's Light, Dark or
  System choice, saved on .onenexora.com. Apps that follow the device by default use
  nexora-theme-system.js and theme-fallback="system" on both elements (ADR-0020).
- The skip link targets #main.
- CSP: script-src and style-src 'self' and font-src 'self' are enough.
