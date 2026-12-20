# CI (GitHub Actions)

Workflow: [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml). It runs on every **pull request to `main`** and every **push to `main`**. A push to a feature or phase branch alone does not run CI — open the PR.

## Jobs

| Job | Runs when these change | What it does |
|---|---|---|
| `changes` | always | Detects which folders changed (`dorny/paths-filter`). A change to `.github/**` or the `Makefile` runs every job. |
| `backend` | `backend/**` | Postgres 17 + pgvector service container; `make be-lint` (ruff, format, mypy); `make be-test` with a coverage report. Coverage gate is 0% for now — raised to 80% on domain modules in Phase 1. |
| `frontend` | `frontend/**` | pnpm install (cached), lint (ESLint + Prettier), typecheck, `i18n:check` (bn/en keys must match), Vitest, production build. Playwright e2e **only on push to `main`** to save minutes. |
| `ml` | `ml/**` | ruff, format check, mypy, pytest with `-m "not gpu"` (tests marked `@pytest.mark.gpu` are skipped — no GPU on GitHub runners). |
| `content` | `content/**` or `ml/**` | `arogya-ml content validate` once it exists (Phase 4); until then prints "no validators yet". |
| `ci` | always | Aggregate: fails if any job above failed or was cancelled; skipped jobs count as success. **This is the only required status check.** |

Concurrency: a new push to the same branch/PR cancels the run still in progress.

Free private-repo plan: 2,000 Actions minutes/month — path filters keep runs short.

## Reading a failure

1. On the PR, click **Details** next to the failed check (or `gh pr checks`, then `gh run view --log-failed`).
2. The `ci` job only summarises — open the job it names (`backend`, `frontend`, …) and expand the red step.
3. Reproduce locally with the same command; every CI step maps to a local one:
   - backend → `make dev` (for Postgres) then `make be-lint` / `make be-test`
   - frontend → `make fe-lint` / `make fe-test` (e2e: `make fe-e2e`)
   - ml → `make ml-lint` / `make ml-test`
   - everything → `make check`
4. Fix, then push again (Claude Code does the fix; the owner pushes).

Common causes: lockfile out of date (run `uv sync` / `pnpm install` and commit the lockfile), a new bn key without its en twin (`i18n:check`), formatting (`uv run ruff format .` or `pnpm exec prettier --write .`).

## Branch protection

If the repo has branch protection (GitHub Pro / Student Pack): Settings → Branches → rule for `main` → *Require status checks* → select **`ci`**. Without it, follow the rule by discipline: never merge with a red `ci`.

## Dependabot

[`.github/dependabot.yml`](../../.github/dependabot.yml): weekly; minor + patch grouped into one PR per folder (frontend npm/pnpm, backend uv, ml uv, GitHub Actions); majors as separate PRs; max 5 open PRs each. Merge grouped PRs when `ci` is green; treat major PRs as a decision (CLAUDE.md DEPENDENCY RULE).
