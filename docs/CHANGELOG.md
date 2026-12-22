# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Repository skeleton: `CLAUDE.md` rules, ADR template, changelog, top-level module folders, `.gitignore`, `.editorconfig`, PR template, project README.
- **Phase 1 — Backend core.** Accounts, roles, patient profile, consent, audit logging, a security baseline and a typed API contract.
  - **Accounts and sign-in** (`/api/v1/auth`): register with email verification (24 h link), login, logout, `GET /me`.
    - Passwords are hashed with argon2id and must be at least 10 characters, not a common password and not the email address.
    - 5 failed logins lock the account for 15 minutes; the error message never reveals whether an account exists.
    - Access tokens are JWTs that last 15 minutes. Refresh tokens rotate on every use, and reusing an old one ends the whole login on every device.
  - **Password reset**: `forgot-password` always answers 202 and emails a 30-minute link that works once. `reset-password` ends every session of that user.
  - **Sessions**: `GET /me/sessions` lists logins per device; one can be ended (`DELETE /me/sessions/{family_id}`) or all at once (`POST /me/sessions/revoke-all`).
  - **Roles**: patient, doctor, facility_admin, reviewer, admin.
    - `require_roles` and `ensure_owner_or_roles` guard the endpoints, and [docs/security/authz-matrix.md](security/authz-matrix.md) lists who may do what.
    - Admins can list users and change role or status at `/api/v1/admin/users`, but not their own.
  - **Admin CLI** `arogyax`: `create-admin` (password prompt), `set-role`, `seed-consents`.
  - **Patient profile** (`GET`/`PUT /api/v1/me/profile`):
    - Fields: name, date of birth, sex, height, weight, district, BD mobile number (stored as `+8801XXXXXXXXX`), emergency contact, known conditions, allergies, preferred reply script.
    - The server computes age and BMI without storing them.
    - A save with an outdated `version` gets 409 with the server's copy.
  - **Consent** (`GET`/`POST /api/v1/me/consents`): four kinds (`online_ai`, `voice_server`, `record_share`, `research_feedback`), kept as append-only history where the latest answer wins.
    - A grant must point at a reviewer-approved text version; revoking always works.
    - `has_consent()` is the check later modules call.
    - Draft bn/en consent texts are in `content/consents/`, awaiting doctor review.
  - **Audit log**:
    - Writes to profile, consent, user role/status and password reset are recorded in the same transaction.
    - Each row stores the request id and a keyed hash of the IP, never the IP itself. Meta holds ids and field names only; keys that could carry raw text are rejected.
    - A database trigger blocks UPDATE, DELETE and TRUNCATE.
    - Admins read it at `GET /api/v1/admin/audit`, with filters and cursor paging.
  - **API contract**: every route has tags, a unique `operationId` and documented error responses in one envelope (`{"error": {code, message, details}}`).
    - `make api-gen` exports `frontend/src/api/openapi.json` and generates `schema.d.ts`.
    - `frontend/src/api/client.ts` is a typed `openapi-fetch` client.
  - Migrations 0002–0004 (users and refresh tokens; profiles and consents; audit log).
- **Phase 2 — Frontend shell.** An installable Bangla/English web app that opens without a network, with every account screen.
  - **Design system and shell**: colour, spacing and touch-size tokens in `src/styles/theme.css`; accessible components in `src/components/ui`; bottom navigation on phones and a side bar on wide screens. The teal colour and the logo are placeholders until the owner picks a brand.
  - **PWA**: web manifest and icons (`pnpm icons` regenerates them from `public/logo.svg`), a service worker that caches the app files and never a personal API answer, an "update available" prompt, and install help.
  - **Online status** comes from probing `/api/v1/health`, not from the browser's own flag, so a Wi-Fi login page counts as offline.
  - **Session**: the access token stays in memory. Refreshing is single-flight across tabs. A cached session keeps working offline.
  - **Screens**: register, verify email, log in, forgot/reset password, onboarding, profile with BMI, settings (language, reply script, consents, sessions) and an admin placeholder.
  - **Local sharing**: `make share` opens a temporary HTTPS tunnel for phones ([docs/setup/local-share.md](setup/local-share.md)). `/api/v1/ws/echo` (not in production) and `backend/scripts/smoke.py` check a running API.
- **Phase 3 — Offline sync engine.** Profile and notes can be read and changed offline and sync by themselves, without losing or duplicating anything.
  - **Server**: `POST /api/v1/sync/push` (up to 200 operations, each applied at most once), `GET /sync/pull` (changes after a cursor) and `GET /sync/status`.
    - Each table has a conflict policy. An edit based on an old version is returned as a conflict with the server's copy and never overwrites it.
    - Profile changes made through `PUT /me/profile` reach other devices through the same change log.
  - **Client**: all writes go through `localWrite`, which stores the row and its outgoing operation together. The engine pushes, pulls and retries with growing delays, one tab at a time.
  - **Personal notes** (Records → My notes): a new synced table for things to tell or ask the doctor.
  - **Conflicts**: both versions side by side, with keep mine, use server, or merge by hand for notes.
  - **Encryption on the device**: personal fields, waiting changes and the refresh token are encrypted with AES-GCM. Optional PIN of at least 6 digits, and a lock after 10 idle minutes ([docs/security/offline-auth.md](security/offline-auth.md)).
  - **Sync & storage page** (More): waiting changes, retry, storage use, persistent storage, a warning when the device clock is more than 5 minutes off, and a debug export without health data.
  - Migration 0005 (change log, processed operations, personal notes).
  - Playwright specs against the real API (`make fe-e2e-api`) cover sign-up and four sync cases: offline edit, repeated push, two-device conflict, interrupted push.

### Changed
- `PUT /me/profile` takes a per-user lock before saving, so change-log numbers for one user always become visible in order.
- `make fe-e2e` now also covers offline start and the manifest. Specs that need the API are a separate Playwright project.
- `make api-gen` writes `openapi.json` with LF line endings on Windows too.
- The backend is now an installable package (`uv_build`) so the `arogyax` console script exists. The Docker image installs it ([ADR-0011](decisions/ADR-0011-backend-packaging-uv-build.md)).
- `FRONTEND_ORIGIN` accepts a comma-separated list. The first entry is used for links in emails.
- `VITE_API_BASE_URL` now means the API origin only (no `/api/v1`); unset means same origin.
- CI: the backend job fails below 80% test coverage on `app/modules`, and fails if `openapi.json` no longer matches the code.

### Security
- Rate limits: login 10/min, register 5/min and forgot-password 3/min per IP; 120/min per user everywhere else. 429 responses carry `Retry-After`.
- CORS allows only `FRONTEND_ORIGIN`, without credentials (the API uses bearer tokens, not cookies).
- Security headers: `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, HSTS in production, and no `server` banner.
- Request bodies are limited to 1 MB.

### Upgrade notes (Phases 2 and 3)
- Run `pnpm install` in `frontend/` and `uv sync` in `backend/`.
- Migration 0005 runs on API start. It also adds existing profiles to the change log, so devices receive them on their first sync.
- Migration 0006 runs on API start. It lets a device repeat a token refresh whose answer was lost without being logged out.
- Windows without Docker: Python has no time zone database there, so the backend needs the `tzdata` package or `PYTHONTZPATH`. Adding it as a dependency is an open decision.

### Upgrade notes (Phase 1)
- Set a strong `JWT_SECRET` (at least 32 bytes) and the `SMTP_*` / `MAIL_FROM` variables in every environment.
- Migrations 0002–0004 run on API start (`alembic upgrade head`).
- On every new environment, create the first admin: `arogyax create-admin --email …`.
- Load consent texts from a repo checkout with `cd backend && uv run arogyax seed-consents`. They are drafts: nobody can grant a consent until a reviewer approves the texts (Phase 4).
- The rate limiter keeps its counts in memory, which is correct for a single API instance only.
