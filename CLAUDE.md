# ArogyaX — Standing rules for Claude Code

## Project
ArogyaX is an offline-first, multilingual (Bangla / English / Banglish / mixed) healthcare PWA for Bangladesh with five connected modules — Arogya AI (centrepiece), Nutrition, Appointments, Telemedicine, Facility & Cost finder — that walks a patient from a health concern to preliminary screening, a verified doctor, consultation & prescription, and cost-aware follow-up. It is a modular monolith: React/TypeScript PWA (`frontend/`), FastAPI + Postgres/pgvector (`backend/`), training workspace (`ml/`), doctor-reviewed data (`content/`), deployment (`infra/`), all on free tiers. It is an academic prototype built to production engineering standards.

- Read [`docs/production-plan/00-design.md`](docs/production-plan/00-design.md) (the spec; decisions D1…D13 / C1…C12) and [`docs/production-plan/README.md`](docs/production-plan/README.md) §4 "Global Constraints" before every task.
- Execute ONE task at a time from the phase files in `docs/production-plan/`.

## Global Constraints (verbatim from docs/production-plan/README.md §4)
- Python **3.12**, Node **22 LTS**, pnpm, uv. Pin exact versions in lockfiles; use the latest stable release at the time of the task unless a prompt says otherwise.
- All timestamps stored **UTC**, displayed **Asia/Dhaka**. All money **integer paisa (BDT)**.
- UI strings only via i18next keys, **bn and en** both required (CI check fails on missing keys).
- Every patient-facing AI answer ends with the disclaimer template; no answer contains a dose, a prescription, or a diagnosis claim.
- Red-flag safety rules run **before** dialogue/LLM on every turn; LLM output never decides urgency.
- Only content with `status = approved` is ever served to patients (server + content-pack builder both enforce).
- Every syncable row: client-generated UUID v7 `id`, `version`, `updated_at`, `deleted_at`, `owner_id`.
- Every endpoint: authn + role/ownership authz + Pydantic validation + audit log for writes to medical data.
- Prices always shown with `source` and `observed_on`; offline cached prices show an age warning.
- Bookings are never shown "confirmed" unless the server confirmed them.
- No new runtime dependency without asking; no `any` in TS without a comment; Ruff + mypy + ESLint + tsc clean.
- Tests first (TDD) for logic; coverage ≥ 80% on backend domain modules and `frontend/src/ai/**`.

## GIT RULE
- Never run `git commit`, `push`, `checkout`, `switch`, `merge`, `rebase`, `reset`, or any `gh pr` command. The owner does all git.
- Read-only git is allowed: `git status`, `git diff`, `git log`.

## SCOPE RULE
- Only touch files the current task names or clearly implies.
- Need to change anything else? Ask first.

## DEPENDENCY RULE
- No new runtime or dev dependency, and no major-version upgrade, unless the task prompt names it.
- Otherwise: stop, present options with trade-offs and a recommendation, and wait.
- If the owner accepts, write `docs/decisions/ADR-NNNN-<slug>.md` from [`docs/decisions/ADR-0000-template.md`](docs/decisions/ADR-0000-template.md).

## DESIGN RULE
- If the task conflicts with `00-design.md`, stop and ask. Do not deviate silently.

## TDD RULE
- For logic: write failing tests first, run them and see them fail, then implement, then run the full test suite of the touched package.

## LONG JOBS RULE
- Never start model training, large downloads, or anything expected to take > 5 minutes.
- Write the script, run a tiny smoke version, and give the owner the exact command to run.

## MEDICAL SAFETY RULE
- Never write patient-facing medical text as final.
- Drafts go to `content/` with status `draft` for doctor review. Only the doctor (reviewer role) can approve.

## SECRETS RULE
- Never print, log, or commit secrets. Read them from the environment.
- When adding an environment variable, update `.env.example` (name + placeholder, never a real value).

## END-OF-TASK REPORT
End every task with:
- **(a) Files changed**
- **(b) Commands you ran + results**
- **(c) Commands the owner must run to verify**
- **(d) Open questions / follow-ups**
- **(e) Suggested commit message** (Conventional Commits: `type(scope): summary`; types `feat, fix, test, docs, chore, ci, refactor, perf, data, ml`)
