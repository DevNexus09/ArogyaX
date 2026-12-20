# Phase 2 — Frontend Shell, PWA & Local Device Preview

**Branch:** `phase-02/frontend-shell`
**Goal:** Installable bilingual PWA shell with design system, auth flows, profile/consent screens, Dexie base, and a local device preview (HTTPS tunnel) for phones and the doctor. Deployment happens at the end of the build (Phase 16).
**Depends on:** Phase 1 merged.
**Exit criteria:** Lighthouse "installable"; app shell loads offline; login/register/profile/consent work against local API; app reachable on a phone through `make share`; WebSocket echo works through the tunnel.

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-02/frontend-shell
```

---

### - [ ] Task 2.1 — Design system & app shell

**🧑 You do first**
- Pick a primary brand colour and provide a simple logo (SVG). If you have none, say so and Claude Code will make a placeholder mark. Put it at `frontend/src/assets/logo.svg`.

**🤖 Prompt for Claude Code**
````text
Task 2.1 — design system + shell. Read CLAUDE.md, design C2, §9 (accessibility ≥95).

- Tailwind v4 theme tokens in src/styles/theme.css: brand primary (from owner or a calm teal), semantic colors (success, warning, danger, info), status colors for sync chips (local, pending, synced, failed), radii, spacing, focus ring. Dark mode via prefers-color-scheme.
- Typography: Noto Sans Bengali for bn, system UI for en; base font 16px, line-height 1.6 for Bangla readability.
- Components in src/components/ui/ (each with a Vitest + Testing Library test incl. an a11y assertion via role/label queries): Button (variants, loading), TextField (label, hint, error, aria-describedby), Select, Checkbox, RadioGroup, Card, Badge, Dialog (focus trap, Esc), Toast/announcer (aria-live polite), Spinner, EmptyState, StatusChip(kind: local|pending|synced|failed) with bn/en labels.
- App shell src/app/AppShell.tsx: top bar (logo, language switch bn/en, online/offline indicator placeholder), mobile bottom nav (Home, Arogya AI, Appointments, Records, More) and desktop side nav; skip-to-content link; route placeholders for each.
- No component library dependency. Minimum touch target 44px.
Tests first. END-OF-TASK REPORT including a screenshot description of the shell at 375px and 1280px (run the dev server and use Playwright to save screenshots to frontend/test-results/ — do not commit them).
````

**✅ Verify (Claude Code runs these)**
```bash
make fe-test && make fe-lint
cd frontend && pnpm dev     # click through at phone width in browser devtools
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(frontend): design tokens, accessible UI primitives and responsive app shell"
git push -u origin phase-02/frontend-shell
```

---

### - [ ] Task 2.2 — PWA: manifest, service worker, offline shell, update flow

**🧑 You do first**
- Generate PNG icons from the logo (192, 512, maskable 512) — Claude Code can do it with a script if you allow `@vite-pwa/assets-generator` (dev dep). Approve when asked.

**🤖 Prompt for Claude Code**
````text
Task 2.2 — PWA. Allowed deps: vite-plugin-pwa (workbox), dev @vite-pwa/assets-generator.

- Manifest: name "ArogyaX", short_name, bn description, lang "bn", start_url "/", display standalone, theme/background colors from tokens, icons incl. maskable.
- Workbox (generateSW or injectManifest — choose injectManifest because later phases add custom SW logic; put SW in src/sw/sw.ts): precache app shell + fonts; runtime: API GET -> NetworkFirst with 5s timeout for /api/v1/manifest only (others are handled by Dexie/sync later, do NOT cache authenticated API responses in Cache Storage); images -> CacheFirst; navigation fallback to index.html.
- src/lib/network.ts: useOnlineStatus() hook (navigator.onLine + periodic HEAD /api/v1/health every 30s when "online" to detect captive portals) — feeds the top-bar indicator.
- Update flow: "New version available — Reload" toast (registerType prompt). Install prompt button in "More" page (beforeinstallprompt; iOS instructions text).
- Offline page component when a route needs network (used later).
Tests: useOnlineStatus with mocked fetch/online events; Playwright e2e: build+preview, load once, set context offline, reload, shell still renders.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make fe-test
cd frontend && pnpm build && pnpm preview
# Chrome DevTools → Application → Manifest (installable), Service Workers active; Network: Offline → reload works
pnpm test:e2e
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(pwa): manifest, injectManifest service worker, offline shell and update prompt"
git push
```

---

### - [ ] Task 2.3 — Dexie base + auth session store

**🤖 Prompt for Claude Code**
````text
Task 2.3 — local DB + auth client. Allowed dep: dexie, dexie-react-hooks. Read design C7, §7.

- src/db/index.ts: Dexie database "arogyax" version 1 with tables: kv (key), session (id='current': user, refreshToken, deviceLabel, lastOnlineAt), profile (id). Export typed table interfaces. Migrations policy comment: never edit a released version, add version(n+1).
- src/auth/session.ts:
  - access token in memory only; refresh token in Dexie session row.
  - login(email,password), logout(), refresh() with single-flight (concurrent 401s trigger one refresh), getAccessToken().
  - openapi-fetch middleware (from Task 1.6 client.ts): attaches bearer, on 401 refreshes once and retries, on refresh failure -> logout + redirect to /login.
  - Offline start: if session row exists and network down, app opens in "offline session" mode with cached user (read-only for server-authoritative features).
- src/auth/AuthProvider.tsx + useAuth(); RequireAuth and RequireRole(roles) route guards.
Tests (fake-indexeddb as dev dep): refresh single-flight, retry after refresh, logout clears Dexie session, offline start uses cached session.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make fe-test && make fe-lint
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(frontend): Dexie database and auth session store with refresh single-flight"
git push
```

---

### - [ ] Task 2.4 — Auth, profile & consent screens

**🤖 Prompt for Claude Code**
````text
Task 2.4 — screens. Use components from 2.1, auth from 2.3, generated API types from 1.6. All strings via i18n (bn + en).

Pages: /register, /verify-email (token from query), /login, /forgot-password, /reset-password, /onboarding (profile form → consents step → done), /profile (edit; shows version-conflict dialog when PUT returns 409: "Your profile changed on another device" with keep-mine / use-server options), /settings (language, reply script preference, sessions list with revoke, consents toggles with text shown), /admin (RequireRole admin|reviewer → placeholder dashboard with links filled in later phases).
Forms: client validation mirrors server rules (password policy, BD phone). Errors from the server error envelope map to field errors.
After login: if no profile → /onboarding.
Tests: component tests per page for validation + submit; Playwright e2e against the real local API: register → read token from Mailpit API (http://localhost:8025/api/v1/messages) → verify → login → onboarding → profile shows BMI.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make dev
make fe-test && cd frontend && pnpm test:e2e && cd ..
# manually: switch to বাংলা, complete onboarding on a phone-sized window
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(frontend): auth, onboarding, profile, consent and settings screens"
git push
```

---

### - [ ] Task 2.5 — Local device preview (phones + doctor) and WebSocket check

> Deployment (staging + production) is done at the end of the build, in **Phase 16** (Task 16.1). Until then everything runs locally; this task makes the local stack reachable from a phone over HTTPS.

**🤖 Claude Code sets up first**
- Installs `cloudflared` (`brew install cloudflared`). Quick tunnels need no Cloudflare account.

**🤖 Prompt for Claude Code**
````text
Task 2.5 — local device preview (no deployment; that is Task 16.1).
- backend: add WebSocket route /api/v1/ws/echo (dev/staging only, behind APP_ENV check) echoing messages, with a test.
- frontend/vite.config.ts: dev-server proxy for /api (including WebSocket upgrade) → http://localhost:8000, so the app and API share one origin in dev; when VITE_API_BASE_URL is unset the client uses the same-origin /api/v1. Allow tunnel hosts in dev (server.allowedHosts: ['.trycloudflare.com']).
- Makefile target `share`: runs `cloudflared tunnel --url http://localhost:5173` and prints the HTTPS URL (service workers, install and web push need HTTPS on a phone). Dev data only — never real patient data.
- backend/scripts/smoke.py <base_url>: checks /health, CORS preflight from FRONTEND_ORIGIN, WS echo round-trip (websockets lib as dev dep), /auth/login returns 401 for a bad password. Used locally now and against staging/prod in Phase 16.
- docs/setup/local-share.md: how to use `make share` for phone testing and for the doctor's review sessions, and its limits (URL changes each run, laptop must stay on).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test
make dev                      # in one terminal
make share                    # in another; open the printed URL on your phone
cd backend && uv run python scripts/smoke.py http://localhost:8000 && cd ..
```
On the phone: the app loads over HTTPS, installs, registers (verification mail arrives in Mailpit at http://localhost:8025), logs in.

**🔀 Git**
```bash
git add -A
git commit -m "feat(dev): local device preview via Vite proxy and Cloudflare quick tunnel, WS echo and smoke script"
git push
```

---

## Finish Phase 2
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 2" && git push
gh pr create --base main --head phase-02/frontend-shell --title "Phase 2: Frontend shell, PWA and local device preview" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-02 -m "Phase 2 complete" && git push origin phase-02
```
