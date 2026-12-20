# ADR-0011 — Backend packaging with uv_build for the `arogyax` CLI

## Status
Accepted

## Date
2026-12-20

## Context
- Task 1.2 asks for an admin bootstrap CLI exposed as the console script `arogyax` (`create-admin`, `set-role`).
- A console script only exists once the project itself is installed, and installing it needs a build backend. Until now `backend/pyproject.toml` had `[tool.uv] package = false` and the Docker image ran `uv sync --no-install-project`, so no script could be installed.
- The runtime image has no `uv` binary, so `docker compose exec api uv run arogyax …` cannot work as written in the Task 1.2 Verify block.

## Options
### Option A — uv_build
- Pros: made by Astral, same toolchain and release train as uv; build-time only; nothing added at runtime.
- Cons: younger than hatchling.
- Cost / size / licence: build-time only, MIT/Apache-2.0.

### Option B — hatchling
- Pros: widely used.
- Cons: a bigger build-time dependency tree, and nothing gained here.
- Cost / size / licence: build-time only, MIT.

### Option C — no console script (`python -m app.cli`)
- Pros: no new dependency.
- Cons: departs from the task's "console script `arogyax`".

## Decision
Option A, chosen by the owner. `[build-system]` is `uv_build>=0.13.9,<0.14`, with `module-name = "app"` and `module-root = ""` so the existing top-level `app/` folder is the package. `[project.scripts] arogyax = "app.cli:app"`.

## Consequences
- The Dockerfile build stage installs the project in editable mode after copying `app/`. The runtime image copies `/app/.venv` and `/app/app` to the same paths, and the editable install points at `/app/app`. Under `make dev`, that is the bind-mounted source, so the CLI always runs the current code.
- `uv` is not added to the runtime image. Inside the container the command is `docker compose -f infra/docker-compose.yml exec api arogyax create-admin --email …`. Locally it is `cd backend && uv run arogyax …`.
- `typer` is a new runtime dependency, named in Task 1.2.

## Owner sign-off
- [x] Approved by owner — chose Option A, 2026-12-20
