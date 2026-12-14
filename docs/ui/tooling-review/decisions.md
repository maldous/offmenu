# UI tooling and design direction

OffMenu keeps its vanilla JavaScript, HTML, CSS, esbuild, and Cloudflare Worker
architecture. UI work must retain meal planning as a primary journey alongside
inventory, shopping, and scan capture.

## Current boundaries

- Keep native controls, DOM rendering, fetch endpoints, validators, and targeted
  contract tests. Do not add React, Preact, NestJS, tRPC, shadcn/ui, or nuqs
  solely to address UI presentation.
- A separately assigned, exact-version Biome pilot may evaluate changed-file
  diagnostics and churn. It must exclude generated assets, datasets, lockfiles,
  and copied vendor material. It does not create a mandatory gate.
- Preserve clear meal, kitchen, plan, shop, and account journeys. Scanning must
  remain fast, reversible, duplicate-protected, and explicit about unknown data.
- Keep large controls, keyboard/focus support, quiet mode, reduced-motion
  support, and a static status path. Test responsive layouts, zoom, long text,
  and RTL content when changing UI surfaces.
- Keep demo behavior visible and honest. Do not invent identity providers,
  capabilities, nutrition completeness, device support, service availability,
  or health claims.

## Evidence required for a UI change

Use synthetic fixtures. Bind each result to its source, serving path, browser,
viewport, and affected controls. Verify CSS and JavaScript responses, keyboard
operation, focus, error states, and source-specific tests. Device camera, audio,
authentication, and provider behavior require their own authorised evidence.
