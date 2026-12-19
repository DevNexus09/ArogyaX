# Phase 16 — Production Release & Maintenance

**Branch:** `phase-16/release`
**Goal:** Production environment on free tiers, deploy pipeline with migrations and rollback, monitoring and backups, complete documentation, `v1.0.0` release, and maintenance playbooks.
**Depends on:** Phase 15 merged with a **go** decision.
**Exit criteria:** Production URLs live; smoke test green on prod; uptime monitor + error tracking active; nightly backup verified by a restore drill; docs complete; GitHub Release `v1.0.0` published.

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-16/release
```

---

### - [ ] Task 16.1 — Production infrastructure & deploy workflow

**🧑 You do first (manual)**
1. HF Space `arogyax-api` (prod): secrets — Neon **prod** `DATABASE_URL`, new `JWT_SECRET`, `JOBS_SECRET`, S3/R2 prod bucket keys, Brevo, VAPID (new pair for prod), LLM keys, `CF_TURN_*`, prescription signing key (base64), `FRONTEND_ORIGIN` (prod Pages URL), `APP_ENV=production`.
2. Cloudflare Pages: production branch `main` → set `VITE_API_BASE_URL` to the prod Space URL. Staging moves to a `staging` Pages environment (preview branch) — Claude Code documents the mapping.
3. GitHub: create **Environments** `staging` and `production` (production with "required reviewers: you" — available on private repos with Pro; otherwise rely on manual `workflow_dispatch`). Add variable `HF_SPACE_PROD`.

**🤖 Prompt for Claude Code**
````text
Task 16.1 — production deploy.
- .github/workflows/deploy-production.yml: trigger on push of tags v*.*.* (and workflow_dispatch with a tag input); environment production; steps: verify tag commit is on main and CI passed for it (gh api check-runs) → push backend to HF_SPACE_PROD → wait for /health → run backend/scripts/smoke_prod.py (health, manifest, CORS, login 401 on bad creds, WS echo DISABLED in prod (expect 404), public verify endpoint) → on failure: re-deploy previous tag automatically and fail the workflow.
- Migrations policy doc docs/ops/migrations.md: expand/contract only (never drop/rename in the same release as code that stops using it); container runs alembic upgrade on start; how to roll back (deploy previous tag; DB stays forward-compatible).
- One-time prod bootstrap runbook docs/ops/bootstrap-production.md: create admin, import content approvals + build/publish pack (or reuse published pack), embed, register models, import nutrition/facilities/catalogue CSVs, set llm_settings, create cron-job.org jobs for prod (slots, reminders, cleanup, warm ping /health every 10 min), create the doctor reviewer account.
- Remove/disable dev-only routes in production (/dev/*, ws echo) with tests.
END-OF-TASK REPORT.
````

**✅ Verify (you)**
```bash
make check
```
(Actual prod deploy happens in Task 16.4 when you push the tag.)

**🔀 Git**
```bash
git add -A
git commit -m "ci(deploy): tag-triggered production deploy with smoke test, auto-rollback and runbooks"
git push -u origin phase-16/release
```

---

### - [ ] Task 16.2 — Monitoring, error tracking & backups

**🧑 You do first**
- Create free accounts: **Sentry** (Developer plan) → two DSNs (backend, frontend); **UptimeRobot** or Better Stack free (or use cron-job.org's failure emails) → monitor prod `/api/v1/health` and the Pages URL.
- Create a GitHub secret `BACKUP_ENCRYPTION_PASSPHRASE` (long random) and keep a copy in your password manager.

**🤖 Prompt for Claude Code**
````text
Task 16.2 — observability & backups. Allowed deps: sentry-sdk[fastapi], @sentry/react.
- Sentry backend + frontend with PII scrubbing: send_default_pii=False, before_send strips request bodies, query strings, and any field named text/message/notes/answer/query; frontend never sends chat content; release = git sha; environment = staging/production. Sample traces 0.1.
- Structured logs: ensure no health text in logs (add a test scanning log output of an assistant/answer + sync push test run for user text).
- /api/v1/health extended: db, s3, llm active provider status, last job runs (no secrets); /api/v1/health/live (cheap, for uptime pings).
- .github/workflows/backup.yml: nightly 02:30 Asia/Dhaka (cron in UTC) — pg_dump prod (custom format) → encrypt with age/gpg using BACKUP_ENCRYPTION_PASSPHRASE → upload as a 7-day-retention workflow artifact AND to the S3 bucket under backups/ (keep 14). Weekly restore drill job: download latest, decrypt, restore into a throwaway Postgres service container, run row-count sanity queries. (Note: Neon free tier also has limited history/PITR — document what it gives.)
- docs/ops/monitoring.md + docs/ops/backup-restore.md (step-by-step manual restore to a new Neon branch).
END-OF-TASK REPORT.
````

**✅ Verify (you)**
```bash
make check
gh workflow run backup.yml && gh run watch       # after merge to main (workflow must exist on default branch)
```

**🔀 Git**
```bash
git add -A
git commit -m "ops: Sentry with PII scrubbing, health checks, encrypted nightly backups and restore drill"
git push
```

---

### - [ ] Task 16.3 — Documentation set

**🤖 Prompt for Claude Code**
````text
Task 16.3 — docs (keep each focused; link, don't duplicate):
- README.md (root): what ArogyaX is, screenshots (owner provides PNGs in docs/img/), architecture diagram (Mermaid), quick start (make dev), links.
- docs/SRS.md: FR-01…FR-09 + NFRs from the proposal, each linked to implementing modules and tests (traceability matrix: requirement → code path → test names → evaluation section).
- docs/architecture/: C4 context + container diagrams (Mermaid), Arogya AI turn sequence diagram, sync sequence diagram, booking transaction diagram, telemed signaling sequence, data model ERD (generated from SQLAlchemy metadata via a script into Mermaid erDiagram).
- docs/user-guide/{bn,en}.md: patients (install, AI assistant, offline, booking, consult, costs, nutrition, privacy), doctors (verification, schedule, consult, prescriptions), reviewers (content review), admins.
- docs/ml/: links to all model cards, data cards, benchmark reports and ADRs; "How a prediction is made" plain-language explainer.
- docs/ops/: already created runbooks — add an index.
- CHANGELOG: v1.0.0 section.
END-OF-TASK REPORT.
````

**✅ Verify (you)**
- Read the user guide in Bangla; ask the doctor to read the doctor/reviewer parts.

**🔀 Git**
```bash
git add -A
git commit -m "docs: SRS traceability, architecture diagrams, bilingual user guides and ML documentation"
git push
```

---

### - [ ] Task 16.4 — Release v1.0.0 & production smoke

**🧑 You do (manual)**
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 16" && git push
gh pr create --base main --head phase-16/release --title "Phase 16: Production release" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-16 -m "Phase 16 complete" && git push origin phase-16
# release:
git tag -a v1.0.0 -m "ArogyaX v1.0.0"
git push origin v1.0.0
gh run watch                       # deploy-production must be green (auto-rollback otherwise)
```
Then follow `docs/ops/bootstrap-production.md` step by step. Finally:
```bash
gh release create v1.0.0 --title "ArogyaX v1.0.0" --notes-file docs/CHANGELOG.md
```

**🤖 Prompt for Claude Code (only if the prod smoke or bootstrap hits a problem)**
````text
Production issue during v1.0.0 bootstrap. Here is the failing step and output: <paste>. Diagnose using docs/ops runbooks and logs I paste; propose the smallest fix as a hotfix (branch hotfix/<slug> from main — I will create it), with a test reproducing the failure. Do not change unrelated code.
````

**✅ Verify (you) — production acceptance checklist**
- [ ] Install PWA on a phone from the prod URL; AI pack downloads; airplane mode → assistant scenario works.
- [ ] Register patient, verify email (real inbox), book demo doctor, receive email + push reminder.
- [ ] Doctor account joins call with patient on two networks; prescription issued, QR verifies.
- [ ] Upload prescription → review → estimate shows sources/dates.
- [ ] Meal plan offline.
- [ ] Admin: switch LLM provider; publish/rollback test; audit shows actions.
- [ ] Sentry receives a test error without PII; uptime monitor green; backup ran.

---

## Hotfix flow (after v1.0.0)
```bash
git switch main && git pull --ff-only
git switch -c hotfix/<slug>
# Claude Code: reproduce with a failing test → fix → verify
git add -A && git commit -m "fix(<scope>): <summary>" && git push -u origin hotfix/<slug>
gh pr create --base main --title "Hotfix: <summary>" --web
gh pr checks --watch && gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a v1.0.1 -m "ArogyaX v1.0.1" && git push origin v1.0.1
```

---

## Maintenance & upgrade playbooks

Each playbook = its own branch `maint/<slug>` → PR → tag a patch/minor release. Claude Code prompts are short because the tooling already exists.

### P1 — Publish updated medical content
1. Edit `content/…` (or ask Claude Code: *"Update guidance topic X per these source changes: … Keep authoring_status ready, run validate."*).
2. `arogyax content import` on staging → doctor reviews → `export-approvals` → commit.
3. `build-pack --version 1.(n+1).0` → `publish-pack` → `content embed` on staging, test, then prod.
4. Clients pick up the new pack on next manifest check.

### P2 — Retrain the NLP model with feedback data
1. Admin → Feedback queue → label → export `ml/data/feedback/feedback_<date>.jsonl`.
2. Prompt: *"Add feedback_<date>.jsonl to training (never to test), rerun leakage check, train-final, export, evaluate vs current version; produce a comparison report. Do not publish."*
3. You compare reports: publish only if no target regresses → `nlp publish --version 1.1.0` → `models register` → admin publishes → clients update. Rollback = admin retire.
4. When the test set no longer reflects real usage, write `test_v2` (never edit v1).

### P3 — Switch or add an LLM provider/model
- Change in `/admin/llm` (no deploy). For a new provider type, prompt: *"Add provider <name> to the LLM router as an OpenAI-compatible provider; tests with respx; admin UI entry."* Re-run `arogyax rag evaluate` before making it default; update ADR-0005.

### P4 — Ollama tunnel URL changed
- Start `infra/ollama/start-ollama-tunnel.sh` → paste the URL in `/admin/llm` → Test. (Permanent fix: named Cloudflare tunnel with your own domain.)

### P5 — Refresh prices (monthly suggested)
- Update `prices.csv` / `facility_test_prices.csv` / `medicines.csv` with new `observed_on` → admin CSV upload → check validation report (stale/outliers) → clients refresh caches online.

### P6 — Rotate secrets / keys
- JWT secret: rotate → all sessions re-login (announce). Prescription signing key: `arogyax keys generate` → add new key, keep old public key in `/api/v1/keys` so old prescriptions still verify. VAPID: rotating invalidates push subscriptions (clients re-subscribe on next open).

### P7 — Add a second screening model (e.g. maternal risk — proposal "later extension")
- New dataset task + data card → Phase 6 pattern (compare, calibrate, doctor bands, ONNX, parity) → new workflow JSON + templates via content review → dialogue engine already supports multiple workflows (entry conditions) → golden conversations → evaluation section. Requires separate clinical validation per the proposal.

### P8 — Dependency upgrades
- Dependabot PRs weekly: merge minor/patch when CI is green. Major upgrades: one `maint/upgrade-<pkg>` branch each; prompt *"Upgrade <pkg> from X to Y following its migration guide; run full checks; list behaviour changes."* Re-run the relevant evaluation if the package touches ML/ONNX/ASR.

### P9 — Moving off free tiers (if usage grows)
- API: HF Space → paid Space or a small VPS with the same Dockerfile. DB: Neon paid tier (same URL). Rooms/rate limits: add Redis (the `shortcut:` comments mark every place). TURN: own coturn on the VPS.
