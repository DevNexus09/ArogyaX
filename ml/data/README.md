# ml/data/

Every dataset ArogyaX trains or evaluates on. Design reference: `docs/production-plan/00-design.md` §6.3.

- `MANIFEST.json` — `{ "relative/path": "sha256" }` for every downloaded or frozen file. Verify with `uv run arogya-ml data verify`. Add an entry whenever a file is downloaded or frozen.
- `raw/` and `cache/` are **git-ignored** (large or licence-restricted). Everything else here is small and committed.
- Never put real patient data in this folder.
