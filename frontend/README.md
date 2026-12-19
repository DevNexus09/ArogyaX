# frontend/

The ArogyaX Progressive Web App: React 19 + TypeScript + Vite + Tailwind, vite-plugin-pwa (Workbox), Dexie (IndexedDB), TanStack Query, React Router, i18next (bn/en). Managed with pnpm.

Hosts the client-side Arogya AI turn pipeline (normalize → langID → ONNX NLP → rules → safety → dialogue → compose) in a Web Worker, the offline sync engine, the nutrition optimizer and the WebRTC client. Deployed to Cloudflare Pages.

See [`docs/production-plan/00-design.md`](../docs/production-plan/00-design.md) §4, §6, §7 and Phase 2.
