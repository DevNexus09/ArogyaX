# frontend/

The ArogyaX Progressive Web App: React 19 + TypeScript + Vite + Tailwind, vite-plugin-pwa (Workbox), Dexie (IndexedDB), TanStack Query, React Router, i18next (bn/en). Managed with pnpm.

Hosts the client-side Arogya AI turn pipeline (normalize → langID → ONNX NLP → rules → safety → dialogue → compose) in a Web Worker, the offline sync engine, the nutrition optimizer and the WebRTC client. Deployed to Cloudflare Pages.

See [`docs/production-plan/00-design.md`](../docs/production-plan/00-design.md) §4, §6, §7 and Phase 2.

## Run it

```bash
make dev            # API, database and mail (repo root)
pnpm install && pnpm dev   # http://localhost:5173, forwards /api to the API
```

| Command                                          | What it does                                                       |
| ------------------------------------------------ | ------------------------------------------------------------------ |
| `pnpm test`                                      | unit and page tests (Vitest, with a fake API and a fake IndexedDB) |
| `pnpm lint && pnpm typecheck && pnpm i18n:check` | static checks                                                      |
| `pnpm test:e2e`                                  | browser tests of the production build; no API needed               |
| `pnpm test:e2e:api`                              | sign-up and sync against the real local API                        |
| `pnpm icons`                                     | regenerate the app icons from `public/logo.svg`                    |

`PW_CHANNEL=chrome` runs the browser tests in an installed Chrome instead of Playwright's download.

## Reading and writing synced data

Pages never write to IndexedDB directly. They read with the hooks in `src/sync/hooks.ts` and write with
`localWrite` / `localDelete` from `src/sync/repository.ts`, which store the change and queue it for the
server in one step. To sync a new table: add it to `src/db/index.ts` (new Dexie version) and
`src/sync/tables.ts`, list its private fields with `registerEncryptedFields`, and register it on the
server in `backend/app/modules/sync/tables.py`.
