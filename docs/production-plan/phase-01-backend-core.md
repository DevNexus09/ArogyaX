# Phase 1 — Backend Core (FR-01)

**Branch:** `phase-01/backend-core`
**Goal:** Accounts, authentication, roles, patient profile, consent, audit logging, security baseline, typed API contract for the frontend.
**Depends on:** Phase 0 merged.
**Exit criteria:** Register → verify email → login → refresh → logout works; role guards tested; profile + consent CRUD; audit rows written for every medical-data write; coverage ≥ 80% on `app/modules`; OpenAPI TS types generated.

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-01/backend-core
```

---

### - [ ] Task 1.1 — Users, password auth, JWT + rotating refresh tokens

**🤖 Claude Code sets up first**
- Generates a strong local `JWT_SECRET` (`python -c "import secrets;print(secrets.token_urlsafe(64))"`) and writes it straight into `.env` without printing it.

**🤖 Prompt for Claude Code**
````text
Task 1.1 — auth module. Read CLAUDE.md, design C7 and §5 Identity.

Allowed new deps: argon2-cffi, pyjwt, email-validator, aiosmtplib.

Implement backend/app/modules/auth/ and backend/app/modules/users/:
- Models: User(id, email citext unique, password_hash, role enum {patient, doctor, facility_admin, reviewer, admin} default patient, status enum {pending_verification, active, suspended}, locale {bn,en} default bn, email_verified_at, failed_login_count, locked_until, created/updated). RefreshToken(id, user_id, family_id, token_hash sha256, device_label, created_at, expires_at, revoked_at, replaced_by).
- app/core/security.py: hash_password, verify_password (argon2id), create_access_token(user_id, role) -> str (15 min, claims sub, role, iat, exp, jti), decode_access_token, new_refresh_token() -> (raw, hash).
- app/core/mailer.py: async send_email(to, subject, text, html=None) via SMTP settings (Mailpit locally). Keep it minimal — Phase 11 extends it.
- Endpoints under /api/v1/auth:
  POST /register {email, password, locale} -> 201; password policy: ≥10 chars, not in a small embedded common-password list (top 1000), not equal to email. Sends verification email with signed token (24h).
  POST /verify-email {token} -> activates.
  POST /login {email, password, device_label} -> {access_token, refresh_token, expires_in, user}. Lockout: 5 failures -> 15 min lock. Generic error message (no user enumeration).
  POST /refresh {refresh_token} -> rotates: old token revoked + replaced_by; REUSE of a revoked token revokes the whole family (theft detection) -> 401.
  POST /logout {refresh_token} -> revokes token.
  GET /me -> current user.
- Dependency get_current_user (Bearer access token) and get_current_active_user.
- Alembic migration.

Tests first (backend/tests/auth/): register happy path + duplicate email (409) + weak password (422); verify email; login success, wrong password, lockout after 5, locked account; refresh rotation; refresh reuse revokes family; logout; /me requires token; expired access token 401. Use Mailpit-free testing by monkeypatching send_email and capturing the token.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test && make be-lint
make migrate
# manual smoke: register via http://localhost:8000/docs, open Mailpit http://localhost:8025, click/copy token, verify, login
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(auth): registration, email verification, JWT access and rotating refresh tokens"
git push -u origin phase-01/backend-core
```

---

### - [ ] Task 1.2 — Roles, authorization helpers, admin bootstrap

**🤖 Prompt for Claude Code**
````text
Task 1.2 — RBAC. Build on Task 1.1 (get_current_active_user, User.role).

- app/core/authz.py:
  require_roles(*roles) -> FastAPI dependency returning the user or 403.
  ensure_owner_or_roles(resource_owner_id, user, *roles) -> raises 403 unless user.id == owner or user.role in roles.
  A Permission matrix doc: docs/security/authz-matrix.md listing role × capability (fill for modules known from design §8; future phases append rows).
- CLI: backend/app/cli.py (typer) with `create-admin --email` (prompts password) and `set-role --email --role`. Console script `arogyax`. Typer is an allowed new dep.
- Admin endpoints /api/v1/admin/users: GET list (filter role/status, paginated), PATCH /{id} {role?, status?} — admin only; writes audit (stub call to an audit function you create as no-op `record_audit(...)` in app/modules/audit/service.py; Task 1.4 implements it).
Tests: each role hitting an admin endpoint (only admin 200); ensure_owner_or_roles unit tests; CLI create-admin with CliRunner.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test
docker compose -f infra/docker-compose.yml exec api uv run arogyax create-admin --email you@example.com
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(authz): role guards, ownership checks, admin user management and bootstrap CLI"
git push
```

---

### - [ ] Task 1.3 — Patient profile + consent

**🧑 You do first**
- Decide the wording of the four consents (design §5: `online_ai`, `voice_server`, `record_share`, `research_feedback`). Claude Code drafts bn/en text into `content/` as **draft**; your doctor/supervisor reviews later in Phase 4 with the rest.

**🤖 Prompt for Claude Code**
````text
Task 1.3 — profiles and consent. Read design §5, §7 (sync mixin fields) and Global Constraints.

- PatientProfile (SyncMixin): user_id unique, full_name, date_of_birth, sex {female, male, other, undisclosed}, height_cm, weight_kg, district, phone (optional, E.164 BD validation +8801XXXXXXXXX), emergency_contact_name/phone, known_conditions (list of strings, user-entered, NOT diagnoses we make), allergies (list), preferred_reply_script {bn, banglish, en, mirror}.
  GET/PUT /api/v1/me/profile (PUT requires matching `version` → 409 with server copy on mismatch; increments version).
  Derived read-only fields: age_years, bmi (1 decimal) — computed, not stored.
- Consent: ConsentText(kind, version, locale, body, status) seeded from content/consents/{kind}.{bn,en}.md (create these as status: draft with plain, short wording). Consent(user_id, kind, text_version, granted bool, at, ip_hash).
  GET /api/v1/me/consents (current state per kind), POST /api/v1/me/consents {kind, granted, text_version} (append-only history; latest wins).
  Helper has_consent(user_id, kind) -> bool used by later modules.
- Audit: call record_audit on profile and consent writes.
Tests: profile create/update, version conflict 409 returns server copy, BD phone validation, bmi/age computation (edge: birthday today, leap day), consent grant/revoke history, has_consent latest-wins.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test && make be-lint
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(users): patient profile with optimistic versioning and consent records"
git push
```

---

### - [ ] Task 1.4 — Audit log

**🤖 Prompt for Claude Code**
````text
Task 1.4 — implement app/modules/audit (replace the no-op from Task 1.2).

- AuditLog(id, at, actor_id nullable, actor_role, action str e.g. "profile.update", entity, entity_id, request_id, ip_hash, meta jsonb). Append-only: no update/delete endpoints; add a DB trigger that raises on UPDATE/DELETE of audit_log (migration).
- record_audit(session, actor, action, entity, entity_id, meta=None) — same transaction as the change it records.
- GET /api/v1/admin/audit — admin only; filters actor, entity, action prefix, date range; cursor pagination by (at,id).
- Never store raw health text in meta — only ids and changed field NAMES. Add a unit test that fails if meta contains a key from a denylist (free_text, notes, message).
Tests: write paths from Tasks 1.2/1.3 now produce audit rows; trigger blocks update/delete; pagination.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(audit): append-only audit log with admin query API"
git push
```

---

### - [ ] Task 1.5 — Security baseline: password reset, rate limits, CORS, headers, sessions

**🤖 Prompt for Claude Code**
````text
Task 1.5 — security baseline. Allowed new dep: slowapi.

- Password reset: POST /auth/forgot-password {email} (always 202, no enumeration; email with 30-min single-use token), POST /auth/reset-password {token, new_password} (revokes all refresh tokens of the user).
- Sessions: GET /api/v1/me/sessions (active refresh-token families with device_label, created, last used), DELETE /api/v1/me/sessions/{family_id}, POST /api/v1/me/sessions/revoke-all.
- Rate limits (slowapi, in-memory store is fine for single instance; comment `shortcut: in-memory limiter, move to Postgres/Redis if >1 instance`): login 10/min/IP, register 5/min/IP, forgot-password 3/min/IP, default 120/min/user.
- CORS: allow only FRONTEND_ORIGIN (comma list) — credentials false (we use bearer tokens).
- Security headers middleware: HSTS (prod), X-Content-Type-Options, Referrer-Policy strict-origin-when-cross-origin, Permissions-Policy minimal, no server banner.
- Request body size limit 1 MB default (uploads get their own limits later).
Tests for each behaviour (rate limit returns 429 with error envelope; CORS preflight allowed/blocked origin; reset revokes sessions).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test && make be-lint
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(security): password reset, session management, rate limiting, CORS and security headers"
git push
```

---

### - [ ] Task 1.6 — API contract for the frontend + coverage gate

**🤖 Prompt for Claude Code**
````text
Task 1.6 — typed contract.
- Ensure every route has response_model, tags, operation_id (snake_case, unique) and documented error responses.
- Script backend/scripts/export_openapi.py writes openapi.json to frontend/src/api/openapi.json.
- Frontend: add dev dep openapi-typescript and runtime dep openapi-fetch. Script "api:gen" generates frontend/src/api/schema.d.ts. Create frontend/src/api/client.ts exporting a configured openapi-fetch client (base URL from env) with a middleware hook placeholder for auth (implemented in Phase 2).
- Makefile target api-gen running both steps. CI: add a step in backend job that regenerates openapi.json and fails if it differs from the committed file (contract drift check).
- Raise the backend coverage gate in CI to --cov-fail-under=80 scoped to app/modules.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make api-gen && git status        # openapi.json + schema.d.ts updated
make check
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(api): OpenAPI contract export, generated TS client types, coverage gate 80%"
git push
```

---

## Finish Phase 1
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 1" && git push
gh pr create --base main --head phase-01/backend-core --title "Phase 1: Backend core (auth, roles, profile, consent, audit)" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-01 -m "Phase 1 complete" && git push origin phase-01
```
**Upgrade notes for PR:** new env vars `JWT_SECRET`, SMTP_*; migrations 0002–000N; admin must be created with `arogyax create-admin` on every new environment.
