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

### Changed
- The backend is now an installable package (`uv_build`) so the `arogyax` console script exists. The Docker image installs it ([ADR-0011](decisions/ADR-0011-backend-packaging-uv-build.md)).
- `FRONTEND_ORIGIN` accepts a comma-separated list. The first entry is used for links in emails.
- `VITE_API_BASE_URL` now means the API origin only (no `/api/v1`); unset means same origin.
- CI: the backend job fails below 80% test coverage on `app/modules`, and fails if `openapi.json` no longer matches the code.

### Security
- Rate limits: login 10/min, register 5/min and forgot-password 3/min per IP; 120/min per user everywhere else. 429 responses carry `Retry-After`.
- CORS allows only `FRONTEND_ORIGIN`, without credentials (the API uses bearer tokens, not cookies).
- Security headers: `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, HSTS in production, and no `server` banner.
- Request bodies are limited to 1 MB.

### Upgrade notes (Phase 1)
- Set a strong `JWT_SECRET` (at least 32 bytes) and the `SMTP_*` / `MAIL_FROM` variables in every environment.
- Migrations 0002–0004 run on API start (`alembic upgrade head`).
- On every new environment, create the first admin: `arogyax create-admin --email …`.
- Load consent texts from a repo checkout with `cd backend && uv run arogyax seed-consents`. They are drafts: nobody can grant a consent until a reviewer approves the texts (Phase 4).
- The rate limiter keeps its counts in memory, which is correct for a single API instance only.
