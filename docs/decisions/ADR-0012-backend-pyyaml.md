# ADR-0012 — Declare PyYAML as a backend dependency

## Status
Accepted

## Date
2026-12-23

## Context
Task 4.6: the backend reads the YAML front-matter of `content/guidance/**` and `content/consents/*`, which has lists and nested sources (design §6.6). PyYAML was already installed through `huggingface-hub` and `uvicorn[standard]`, but not declared.

## Options
### Option A — declare `pyyaml`
- Pros: the import cannot break when another package drops it; nothing new is installed.
- Cons: one more line to keep up to date.
- Cost / size / licence: free, no added size, MIT.

### Option B — rely on it being installed by other packages
- Pros: no change to `pyproject.toml`.
- Cons: an unrelated upgrade could break content import.
- Cost / size / licence: same package.

### Option C — `python-frontmatter`, as in `ml/`
- Pros: same parser as the ml workspace.
- Cons: a new package that itself needs PyYAML, to save a few lines.
- Cost / size / licence: free, small, MIT.

## Decision
Option A.

## Consequences
`pyyaml` is listed in `backend/pyproject.toml`. Only `yaml.safe_load` is used.

## Owner sign-off
- [x] Approved by owner — in chat, 2026-12-23
