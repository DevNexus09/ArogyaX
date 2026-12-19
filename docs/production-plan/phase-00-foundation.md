# Phase 0 — Foundation

**Branch:** `phase-00/foundation`
**Goal:** Monorepo skeleton, project rules for Claude Code, local dev stack, CI, and verified free-tier accounts. Nothing product-facing yet.
**Depends on:** nothing.
**Exit criteria:** `make dev` starts Postgres+pgvector, MinIO, Mailpit, API (`/health` 200) and frontend; `make check` passes; CI green on the PR; all accounts created and secrets stored; ADR-0001 committed.

## Start
```bash
cd ~/Projects/ArogyaX
git switch main
git pull --ff-only
git switch -c phase-00/foundation
```

---

### - [ ] Task 0.1 — Repo skeleton, CLAUDE.md, plan docs

**Goal:** Commit the plan, create the top-level layout and the rules file Claude Code loads automatically.

**🧑 You do first**
- Nothing. (The plan files already exist in `docs/production-plan/`.)

**🤖 Prompt for Claude Code**
````text
You are setting up the ArogyaX monorepo. Read docs/production-plan/README.md and docs/production-plan/00-design.md fully first.

Create ONLY these files (no app code yet):

1. CLAUDE.md at repo root — the standing rules for every future task. Include, as concise bullet sections:
   - Project one-paragraph summary + pointer to docs/production-plan/00-design.md and README.md "Global Constraints" (copy the Global Constraints list verbatim into CLAUDE.md).
   - GIT RULE: never run git commit/push/checkout/switch/merge/rebase/reset or gh pr commands. The owner does git. You may run read-only git (status, diff, log).
   - SCOPE RULE: only touch files the current task names or clearly implies; if you need to change anything else, ask first.
   - DEPENDENCY RULE: no new runtime/dev dependency and no major-version upgrade unless the task prompt names it; otherwise stop, present options with a recommendation, and wait. If accepted, write docs/decisions/ADR-NNNN-<slug>.md (template below).
   - DESIGN RULE: if the task conflicts with 00-design.md, stop and ask.
   - TDD RULE: for logic, write failing tests first, run them, then implement, then run the full test suite of the touched package.
   - LONG JOBS RULE: never start model training, large downloads or anything > 5 minutes; write the script, run a tiny smoke version, and give the owner the exact command to run.
   - MEDICAL SAFETY RULE: never write patient-facing medical text as final; drafts go to content/ with status "draft" for doctor review.
   - SECRETS RULE: never print, log, or commit secrets; read from env; update .env.example when adding a variable.
   - END-OF-TASK REPORT format: (a) files changed, (b) commands you ran + results, (c) commands the owner must run to verify, (d) open questions / follow-ups, (e) suggested commit message in Conventional Commits form.
2. docs/decisions/ADR-0000-template.md — sections: Status, Date, Context, Options (with trade-offs), Decision, Consequences, Owner sign-off.
3. docs/CHANGELOG.md — Keep-a-Changelog format with an "Unreleased" section.
4. Directory placeholders with a short README.md each explaining purpose: frontend/, backend/, ml/, content/, infra/.
5. .gitignore covering Node, Python, uv, .venv, __pycache__, .pytest_cache, .mypy_cache, .ruff_cache, coverage, dist, build, .env, .env.*, !.env.example, *.onnx, ml/artifacts/, ml/data/raw/, ml/data/cache/, .DS_Store, playwright-report, test-results.
6. .editorconfig (utf-8, lf, 2 spaces; 4 for *.py).
7. .github/pull_request_template.md with sections: Phase & tasks covered (checkbox list), Summary, How I verified (commands + results), Screenshots (UI), Upgrade / migration notes (new env vars, migrations, model/content versions), Medical-content impact (none / needs doctor review / reviewed), Checklist (CI green, no secrets, bn+en strings, CHANGELOG updated).
8. Replace README.md at root with a project README: name, one-line pitch, module list, repo layout, link to docs/production-plan/README.md, "Status: in development". Keep it short.

Do not create package.json, pyproject or any code. End with the END-OF-TASK REPORT.
````

**✅ Verify (you)**
```bash
git status            # only new docs/config files
cat CLAUDE.md         # rules present, Global Constraints copied
```

**🔀 Git**
```bash
git add -A
git commit -m "chore(repo): add production plan, CLAUDE.md rules and monorepo skeleton"
git push -u origin phase-00/foundation
```

---

### - [ ] Task 0.2 — Free-tier accounts, limits check, ADR-0001 (manual-heavy)

**Goal:** Confirm the hosting map in design C6 still holds today, create accounts, store secrets.

**🧑 You do first (manual, ~2–3 h)**
1. Create accounts (use a project email; enable 2FA everywhere):
   - **Neon** (Postgres) → create project `arogyax`, region closest to Bangladesh (Singapore). Create branches `staging` and `main`(prod). Copy both connection strings.
   - **Hugging Face** → create two **Docker Spaces**: `arogyax-api-staging`, `arogyax-api` (CPU basic, **public** visibility — required so the browser can reach it; backend code will be visible there). Create one public **model repo** `arogyax-models` and a **write token**.
   - **Cloudflare** → Pages (connect GitHub, private repo access), R2 (enable; if it asks for a card you don't want to add, skip R2 and use Supabase Storage instead — create a Supabase project and enable its S3 endpoint), **Realtime TURN** (create a TURN key; copy key id + API token).
   - **Brevo** → verify a single sender email; create SMTP key.
   - **Groq** and **OpenRouter** → API keys.
   - **cron-job.org** → account only (jobs created in Phase 11).
2. On each provider's pricing page, record today's free limits in the table the prompt below will create (RAM, storage, sleep rules, bandwidth, rate limits). Flag anything that changed vs design C6.
3. Store secrets: GitHub repo → Settings → Secrets and variables → Actions: add `HF_TOKEN`, `NEON_STAGING_URL`, `NEON_PROD_URL` (more get added in later phases). Keep a local copy in a password manager — **never** in the repo.
4. Generate a local `.env` from `.env.example` after Claude Code creates it.

**🤖 Prompt for Claude Code**
````text
Task 0.2. Create docs/decisions/ADR-0001-hosting.md from the ADR template, recording design decision C6 (hosting map) with a "Free-tier limits as checked on <date>" table having columns: Provider, Service, Limit, Our expected usage, Risk, Mitigation. Pre-fill rows for: Cloudflare Pages, Hugging Face Spaces (CPU basic), Hugging Face Hub, Neon, Cloudflare R2 / Supabase Storage, Cloudflare Realtime TURN, Metered Open Relay (fallback), Brevo, Groq, OpenRouter, cron-job.org, GitHub Actions (private repo minutes). Leave the "Limit" cells as "TO FILL (owner)" — I will fill them from the provider pages. Add a "Mitigations" section: cron ping to keep the HF Space warm, path-filtered CI, Neon autosuspend tolerance (retry on connect), TURN fallback order, LLM fallback order.

Also create:
- .env.example at repo root listing every variable the design implies, grouped and commented: APP_ENV, API_BASE_URL, FRONTEND_ORIGIN, DATABASE_URL, JWT_SECRET, JWT_ACCESS_TTL_MIN=15, REFRESH_TTL_DAYS=30, S3_ENDPOINT, S3_BUCKET, S3_ACCESS_KEY, S3_SECRET_KEY, SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, MAIL_FROM, VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_SUBJECT, LLM_GROQ_API_KEY, LLM_OPENROUTER_API_KEY, LLM_OLLAMA_BASE_URL, LLM_OLLAMA_TOKEN, CF_TURN_KEY_ID, CF_TURN_API_TOKEN, HF_TOKEN, HF_MODELS_REPO, JOBS_SECRET, PRESCRIPTION_SIGNING_KEY_PATH, SENTRY_DSN (optional). Local-dev defaults point at docker-compose services (to be created in Task 0.3): postgres on 5432, minio on 9000, mailpit SMTP 1025.
- docs/setup/accounts.md: a checklist of the accounts above, which secret goes where (GitHub Actions / HF Space secrets / Cloudflare Pages env / local .env), and a rotation note.

No code. END-OF-TASK REPORT.
````

**✅ Verify (you)**
- Fill every `TO FILL (owner)` cell in ADR-0001. If any provider no longer fits, stop and discuss an alternative before continuing (decision gate **G0**).
- `cp .env.example .env` and fill local values (local dev only needs the defaults).

**🔀 Git**
```bash
git add -A
git commit -m "docs(infra): ADR-0001 hosting free-tier limits, env template, accounts checklist"
git push
```

---

### - [ ] Task 0.3 — Backend scaffold + local dev stack

**Goal:** Running FastAPI skeleton with DB session, migrations, health check, tests, lint, and Docker Compose.

**🧑 You do first**
- Install: Docker Desktop, `uv` (`curl -LsSf https://astral.sh/uv/install.sh | sh`), Python 3.12 via `uv python install 3.12`.

**🤖 Prompt for Claude Code**
````text
Task 0.3 — backend scaffold. Read CLAUDE.md and 00-design.md §4 and C3/C6/C12.

Build in backend/:
- uv project (pyproject.toml), Python 3.12. Dependencies allowed for this task: fastapi, uvicorn[standard], pydantic, pydantic-settings, sqlalchemy[asyncio], asyncpg, alembic, pgvector, structlog, httpx. Dev: pytest, pytest-asyncio, pytest-cov, ruff, mypy, types-* as needed.
- Layout:
  backend/app/main.py            -> create_app() factory; mounts routers under /api/v1
  backend/app/core/config.py     -> Settings(BaseSettings) reading .env; fields for every variable in .env.example relevant to backend
  backend/app/core/db.py         -> async engine, async_sessionmaker, get_session dependency; connect retry (3 tries, backoff) for Neon autosuspend
  backend/app/core/logging.py    -> structlog JSON logging, request-id middleware
  backend/app/core/errors.py     -> consistent error envelope {"error":{"code","message","details"}} + handlers for HTTPException, RequestValidationError, unhandled
  backend/app/models/base.py     -> DeclarativeBase; mixins: UUIDPk (uuid7 generated if absent), Timestamps(created_at, updated_at UTC), SyncMixin(version int default 1, deleted_at nullable, owner_id uuid nullable) — used by later phases
  backend/app/modules/__init__.py -> empty; each later module = backend/app/modules/<name>/{router.py,schemas.py,service.py,models.py}
  backend/app/modules/health/router.py -> GET /api/v1/health returns {"status":"ok","db":"ok|down","version":<git sha or "dev">}
  backend/alembic/ + alembic.ini configured for async + autogenerate from Base.metadata; first migration enables extensions: vector, pg_trgm, citext.
  backend/tests/conftest.py -> test DB fixture against docker-compose Postgres (database arogyax_test, created if missing), transaction-per-test rollback, httpx AsyncClient fixture.
  backend/tests/test_health.py -> tests: health returns 200 with db ok; error envelope shape for 404 and validation error.
  backend/Dockerfile -> multi-stage, non-root user, runs alembic upgrade head then uvicorn on $PORT (default 7860 for HF Spaces).
- Ruff (lint+format, line length 100) and mypy (strict for app/) config in pyproject.

At repo root:
- infra/docker-compose.yml: postgres (image pgvector/pgvector:pg17, volume, healthcheck), minio (+ init job creating bucket arogyax-dev), mailpit (SMTP 1025, UI 8025), api (build backend, depends_on healthy postgres, env from .env, hot reload mount).
- Makefile with targets: dev (compose up), down, logs, be-test, be-lint (ruff check + ruff format --check + mypy), migrate, revision m="msg", check (runs all lint+tests that exist; extended in later tasks).

Write the tests first, run them (they fail), implement, run again. Start compose yourself only if Docker is running; otherwise give me the commands. END-OF-TASK REPORT.
````

**✅ Verify (you)**
```bash
make dev                       # wait for healthy containers
curl -s localhost:8000/api/v1/health    # {"status":"ok","db":"ok",...}  (port per compose)
make be-test                   # all pass
make be-lint                   # clean
open http://localhost:8025     # Mailpit UI loads
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(backend): FastAPI scaffold, async DB, alembic, health check, docker-compose dev stack"
git push
```

---

### - [ ] Task 0.4 — Frontend scaffold

**Goal:** Vite + React + TS + Tailwind app with lint, unit tests and Playwright wired (no features).

**🧑 You do first**
- Install Node 22 LTS and pnpm (`corepack enable && corepack prepare pnpm@latest --activate`).

**🤖 Prompt for Claude Code**
````text
Task 0.4 — frontend scaffold. Read CLAUDE.md and design C2.

In frontend/ create a pnpm Vite React 19 + TypeScript (strict) app. Allowed deps for this task: react, react-dom, react-router, @tanstack/react-query, i18next, react-i18next, tailwindcss (v4) + its Vite plugin, clsx. Dev: vitest, @testing-library/react, @testing-library/user-event, @testing-library/jest-dom, jsdom, @playwright/test, eslint (flat config) + typescript-eslint + eslint-plugin-react-hooks + eslint-plugin-jsx-a11y, prettier.

Structure (empty-ish but real):
  src/main.tsx, src/App.tsx (router with "/" placeholder page), src/app/providers.tsx (QueryClient, i18n), src/i18n/{index.ts, bn.json, en.json} with a "app.name" key in both,
  src/lib/env.ts (typed import.meta.env access: VITE_API_BASE_URL),
  src/test/setup.ts, src/App.test.tsx (renders app name in bn by default and en after language switch),
  e2e/smoke.spec.ts (loads "/", sees app name), playwright.config.ts (webServer = vite preview),
  scripts/check-i18n.ts — fails (exit 1) if bn.json and en.json key sets differ; add as "i18n:check" script.
Bangla font: self-host Noto Sans Bengali (woff2 under public/fonts, @font-face, font-display swap) — no Google Fonts CDN (offline-first).
package.json scripts: dev, build, preview, test, test:e2e, lint, typecheck, i18n:check.
Root Makefile: add fe-test, fe-lint (lint+typecheck+i18n:check), fe-e2e; extend `check`.

TDD for App.test.tsx and check-i18n (test it with two fixture JSONs). END-OF-TASK REPORT.
````

**✅ Verify (you)**
```bash
cd frontend && pnpm install && cd ..
make fe-test && make fe-lint
cd frontend && pnpm exec playwright install chromium && pnpm test:e2e && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(frontend): Vite React TS scaffold with Tailwind, i18n bn/en, Vitest, Playwright"
git push
```

---

### - [ ] Task 0.5 — ML workspace + content workspace scaffold

**Goal:** `ml/` uv project for training/eval scripts and `content/` folder conventions.

**🧑 You do first**
- Check `nvidia-smi` works on your GPU PC (training later runs there). If the GPU PC is a different machine from your dev machine, note it — Claude Code will write scripts that run on either.

**🤖 Prompt for Claude Code**
````text
Task 0.5 — ml/ and content/ scaffolds. Read CLAUDE.md, design §6.3–6.6.

ml/:
- uv project, Python 3.12, package name arogya_ml under ml/src/arogya_ml/. Deps allowed now: numpy, pandas, scikit-learn, pyyaml, rich, typer, jsonschema. Dev: pytest, ruff, mypy. (torch/transformers/onnx etc. are added in Phase 5/6 tasks.)
- Folders: ml/data/{raw,cache,synthetic,test_handwritten,ucidiabetes,asr_eval}/ each with README (purpose, provenance rule, "raw/ and cache/ are git-ignored"), ml/artifacts/ (ignored), ml/reports/ (committed markdown/JSON eval reports), ml/scripts/.
- ml/src/arogya_ml/datasets/checksums.py: verify_manifest(path) reading a data/MANIFEST.json of {file: sha256}; CLI `uv run arogya-ml data verify`. Test it.
- ml/src/arogya_ml/cli.py typer app registered as console script arogya-ml.

content/:
- Folders: content/ontology/, content/safety/, content/workflows/, content/templates/, content/guidance/, content/nlp/, content/fixtures/, content/schemas/ — each with README stating: format, who edits, review requirement (doctor approval for ontology/safety/workflows/templates/guidance), and that status values are draft | in_review | approved | retired.

Makefile: ml-test, ml-lint; extend check. END-OF-TASK REPORT.
````

**✅ Verify (you)**
```bash
cd ml && uv sync && uv run pytest && uv run arogya-ml --help && cd ..
make check
```

**🔀 Git**
```bash
git add -A
git commit -m "chore(ml,content): ML workspace and content folder conventions"
git push
```

---

### - [ ] Task 0.6 — CI pipeline + Dependabot

**Goal:** GitHub Actions running path-filtered jobs with one required aggregate check named `ci`.

**🧑 You do first**
- Nothing (secrets from 0.2 already stored).

**🤖 Prompt for Claude Code**
````text
Task 0.6 — CI. Create .github/workflows/ci.yml triggered on pull_request to main and push to main:
- job "changes": dorny/paths-filter to detect frontend/**, backend/**, ml/**, content/**, .github/**.
- job "backend" (if backend or .github changed): ubuntu, service container pgvector/pgvector:pg17, uv setup with cache, `make be-lint`, `make be-test` with coverage report (fail under 80% for app/modules once modules exist — set --cov-fail-under=0 for now with a TODO comment referencing Phase 1).
- job "frontend": pnpm cache, install, lint, typecheck, i18n:check, test, build. Playwright e2e only on push to main (to save minutes).
- job "ml": uv, ruff, mypy, pytest (skip GPU tests via marker "gpu").
- job "content": runs `uv run arogya-ml content validate` IF that command exists (it is added in Phase 4) — for now a placeholder step that echoes "no validators yet".
- job "ci": needs all above, `if: always()`, fails if any needed job failed (skipped counts as success). This is the single required status check.
- concurrency group per ref with cancel-in-progress.
Also create .github/dependabot.yml: weekly, grouped minor+patch updates for npm (frontend/), pip/uv (backend/, ml/), github-actions; major updates as separate PRs; limit 5 open PRs.
Add docs/setup/ci.md explaining the jobs and how to read failures. END-OF-TASK REPORT.
````

**✅ Verify (you)**
```bash
git add -A && git commit -m "ci: path-filtered GitHub Actions pipeline and Dependabot" && git push
gh run watch            # pick the latest run; all jobs green
```
*(This task's commit is the verify step, because CI only runs on GitHub.)*

---

## Finish Phase 0
```bash
# update CHANGELOG "Unreleased" with Phase 0 summary first (ask Claude Code or edit yourself), commit:
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 0" && git push
gh pr create --base main --head phase-00/foundation --title "Phase 0: Foundation" --web
# fill the template in the browser → Create PR
gh pr checks --watch
# review the Files tab on GitHub, then:
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-00 -m "Phase 0 complete: foundation" && git push origin phase-00
git fetch --prune
```
Then (GitHub Pro only) enable branch protection on `main` requiring the `ci` check.
