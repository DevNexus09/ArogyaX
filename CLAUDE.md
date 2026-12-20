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
- Read-only git is allowed: `git status`, `git diff`, `git log`. Read-only GitHub CLI is allowed after the owner pushes: `gh run watch`, `gh run view`, `gh pr checks`.

## EXECUTION RULE (who runs what)
- Start of every task: take the task number from the prompt (e.g. `Task 0.4`) and open that task's section in `docs/production-plan/phase-NN-*.md` (NN = the number before the dot). Read its 🤖 setup, 🧑 owner and ✅ Verify blocks — the pasted prompt does not include them. If no task number is given, ask which task it is.
- Claude Code runs every non-git command a task needs: installing tools and requirements (Homebrew, uv, pnpm, Docker images, CLIs), creating `.env` from `.env.example`, generating local dev secrets (written straight into `.env`, never printed), starting/stopping the local stack, migrations, and **every command in the task's ✅ Verify block**. Report each command and its result.
- Long installs/downloads run in the background; check they finished before continuing.
- The owner does only: git (the 🔀 blocks and Start/Finish blocks), and steps Claude Code cannot do — typing a password or sudo prompt, accepting licence/terms, creating accounts on websites, pasting API keys/secrets, decisions at gates, doctor sessions, collecting data, and checks that need human eyes or a real phone. When one of these blocks a step, stop, give the exact one-line instruction, and continue after the owner confirms.
- Steps on another machine (the owner's GPU PC) are run by the owner unless an SSH host is set up; give exact commands.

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
- Model training, large dataset downloads, or anything expected to take > 5 minutes: write the script, run a tiny smoke version, then ask the owner for a go-ahead and run it in the background (or give the command if it must run on the GPU PC). Installs are not long jobs: just run them in the background.

## MEDICAL SAFETY RULE
- Never write patient-facing medical text as final.
- Drafts go to `content/` with status `draft` for doctor review. Only the doctor (reviewer role) can approve.

## SECRETS RULE
- Never print, log, or commit secrets. Read them from the environment.
- When adding an environment variable, update `.env.example` (name + placeholder, never a real value).

## END-OF-TASK REPORT
End every task with:
- **(a) Files changed**
- **(b) Commands you ran + results** — including installs and every ✅ Verify command (pass/fail, key output)
- **(c) What the owner must do** — the git commands for this task, plus any step only the owner can do (password, terms, account, secret, human/phone check)
- **(d) Open questions / follow-ups**
- **(e) Suggested commit message** (Conventional Commits: `type(scope): summary`; types `feat, fix, test, docs, chore, ci, refactor, perf, data, ml`)
