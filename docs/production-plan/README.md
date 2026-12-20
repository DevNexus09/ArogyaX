# ArogyaX — Production Implementation Plan

> **For agentic workers (Claude Code):** You are executing ONE task at a time from the phase files below. Read `CLAUDE.md` (repo root, created in Task 0.1) and `docs/production-plan/00-design.md` before every task. The owner handles **all git operations** — never run `git commit`, `git push`, `git checkout`, `git merge` or `gh pr …` yourself. **You run everything else**: installs, setup and every ✅ Verify command (rule EXECUTION in `CLAUDE.md`).

**Goal:** Build ArogyaX — an offline-first, multilingual (Bangla / English / Banglish) healthcare PWA with five connected modules — from an empty repo to a production deployment on free tiers.

**Architecture:** Modular monolith. React/TypeScript PWA (Dexie, Service Worker, Web Workers running ONNX models) + FastAPI backend (Postgres/pgvector) + `ml/` training workspace + `content/` doctor-reviewed data. The Arogya AI turn pipeline runs in the browser in both offline and online modes; the server adds hybrid retrieval, switchable LLM generation, sync, and the connected services.

**Tech Stack:** React 19, TypeScript, Vite, Tailwind, vite-plugin-pwa, Dexie, TanStack Query, i18next, onnxruntime-web, @huggingface/transformers, WebLLM · Python 3.12, FastAPI, SQLAlchemy 2 async, Alembic, Pydantic v2, uv · PyTorch, Transformers, scikit-learn, XGBoost, skl2onnx, Optimum · Postgres 17 + pgvector · WebRTC · Docker.

**Spec:** [`00-design.md`](00-design.md) — every decision referenced as D1…D13 / C1…C12 lives there.

---

## 1. How to use this plan (the loop)

### 1.1 Per phase
1. **Start the phase** — run the phase's *Start* git block (creates the phase branch from an up-to-date `main`).
2. Do the tasks **in order**, one at a time (loop below).
3. **Finish the phase** — run the phase's *Finish* block: open PR → wait for green CI → review → squash-merge → tag → clean up.

### 1.2 Per task (never batch tasks)
```
┌─ 1. 🧑 Manual work  ── only what needs you: accounts, secrets, data, decisions, doctor
├─ 2. 🤖 Prompt       ── paste the task's prompt into Claude Code (NOT auto mode)
│                         approve/deny each tool call; answer its questions
├─ 3. 🤖 Build+verify ── Claude Code installs what the task needs, implements, and runs
│                         every ✅ Verify command itself, reporting results
├─ 4. 🔍 Review       ── git status · git diff --stat · git diff  (read it!) + its report
├─ 5. 🔀 Commit+push  ── run the task's git block (one commit per task)
└─ 6. 📝 Tick         ── tick the task's checkbox in the phase file (include in next commit)
```
**✅ Verify blocks are run by Claude Code**, not by you. Lines in them that need a human (a real phone, your judgement, the doctor) or a step only you can do (Mac password, accepting terms, pasting a secret) are the exception: Claude Code stops, tells you exactly what to do, and continues after you confirm. Machine setup in a "🧑 You do first" block (installs, `.env`, keys you can generate locally) is done by Claude Code too.

If verification fails, Claude Code fixes it in the **same** session and re-runs the checks. Do not commit red work.

If Claude Code wants to deviate from the design, add a dependency not named in the prompt, or upgrade a major version: it must **stop and ask** (rule in `CLAUDE.md`). If you accept, it writes an ADR in `docs/decisions/` that you commit with the task.

### 1.3 Useful recovery commands
```bash
git restore --staged .            # unstage everything
git restore <file>                # throw away uncommitted changes to one file
git stash push -m "wip"           # park uncommitted work
git revert <sha>                  # undo a pushed commit safely (new commit)
git commit --amend --no-edit      # fix the last commit BEFORE pushing only
```

---

## 2. Git & GitHub conventions

| Item | Convention |
|---|---|
| Default branch | `main` — never commit directly after Task 0.1 lands |
| Phase branch | `phase-NN/<slug>` e.g. `phase-05/ai-nlp-pipeline` |
| Commit message | Conventional Commits: `type(scope): summary` — types `feat, fix, test, docs, chore, ci, refactor, perf, data, ml` |
| Commit unit | exactly one task = one commit (fix-ups for the same task before pushing: `--amend`) |
| PR | one per phase, opened with `gh pr create --web` so you fill the PR template in the browser |
| Merge | **squash merge** after CI green + your review; branch auto-deleted |
| Tags | after each merge: annotated tag `phase-NN` on `main`; final release `v1.0.0` |
| Secrets | never committed; `.env` is git-ignored; CI/hosting secrets live in GitHub / HF / Cloudflare settings |

**Branch protection on a private repo** needs GitHub Pro (free with the GitHub Student Developer Pack). If you have it: Settings → Branches → add rule for `main`: *Require a pull request*, *Require status checks: `ci`*, *Do not allow bypassing*. If you don't: follow the rule by discipline — CI still runs on every PR.

**GitHub Actions minutes:** private repo free plan = 2,000 min/month. CI is path-filtered (frontend / backend / ml / content jobs only run when their folder changes) to stay well inside it.

---

## 3. Human-in-the-loop map

### 3.1 Roles
- **Owner (you)** — git, accounts, secrets, passwords/terms prompts, data collection, model picks, human checks (real phone, doctor), merges.
- **Doctor (reviewer)** — gets a `reviewer` account in the app (Phase 4). Approves medical content. Nothing medical reaches patients with status ≠ `approved` (enforced in code).
- **Claude Code** — installs tools, writes code, tests, scripts, docs; runs tests and every verify command; never does git; stops at decision points and at steps only you can do.

### 3.2 Decision gates (you must decide before the task continues)
| Gate | Task | Decision | Recorded in |
|---|---|---|---|
| G0 | 16.1 | Free-tier providers still valid (limits table) | `docs/decisions/ADR-0001-hosting.md` |
| G1 | 4.2/4.3/4.4/4.5 | Doctor approves ontology, red flags, workflow, KB topics | in-app review log |
| G2 | 5.1 | Synthetic batch accepted (≤5% label errors in sample) | `ml/data/synthetic/REVIEW_LOG.md` |
| G3 | 5.7 | NLP base model pick | `ADR-0002-nlp-model.md` |
| G4 | 6.2/6.3 | Diabetes model pick + threshold/bands (doctor) | `ADR-0003-screening-model.md` |
| G5 | 8.2 | Embedding model pick | `ADR-0004-embeddings.md` |
| G6 | 8.6 | LLM models per provider + default provider | `ADR-0005-llm-providers.md` |
| G7 | 9.1 | Offline + online ASR model pick | `ADR-0006-asr.md` |
| G8 | 9.4 | WebLLM model pick (or drop the feature) | `ADR-0007-webllm.md` |
| G9 | 10.3 | LP solver library | `ADR-0008-lp-solver.md` |
| G10 | 13.3 | OCR path (Tesseract only vs + vision LLM) | `ADR-0009-ocr.md` |
| G11 | 15.5 | Release go/no-go from evaluation report | `docs/evaluation/REPORT.md` |

### 3.3 "Upgrade information" — how you hear about changes
- Claude Code **never** silently upgrades: a major-version bump, new dependency, or design deviation → it stops, explains options + recommendation, waits.
- **Dependabot** (Task 0.4) opens weekly grouped PRs for npm/pip/actions; you review those like any PR (CI must pass).
- Each phase PR template has an **"Upgrade / migration notes"** section — anything a later phase or deploy must know (new env var, migration, model version) goes there.
- `docs/CHANGELOG.md` updated in every phase's last task.
- Maintenance playbooks (retrain NLP, publish content pack, swap LLM provider, rotate keys, refresh prices, add a screening model) are in [phase-16](phase-16-release.md#maintenance--upgrade-playbooks).

---

## 4. Global Constraints (apply to every task)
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

## 5. Review Focus (failure modes no single task naturally exercises — each has a pinned test)
1. **Mixed-script & messy input** ("amar জ্বর 3 din dhore", emojis, ALL CAPS, Bangla digits, empty string, 5,000-char paste) → pipeline never throws; returns clarify template. *Pinned in Task 5.3 + 7.7.*
2. **Negated red flags** ("buke betha nai", "no chest pain") → must NOT trigger emergency; un-negated must. *Pinned in Task 4.3 + 5.5.*
3. **Device storage full / quota exceeded / model download interrupted** → app stays usable, typed fallback, resumable download, old pack kept. *Pinned in Task 7.1.*
4. **Same op pushed twice / app killed mid-sync / two devices edit one profile** → no duplicates, no silent loss, conflict surfaced. *Pinned in Task 3.3 + 15.2.*
5. **Clock skew & timezone edges** (booking at 23:30 Dhaka = previous UTC day, device clock wrong by hours) → correct slot dates, server time authoritative. *Pinned in Task 11.2 (slot generation) + 11.3 (server time) + 15.2 (skew chaos test).*

---

## 6. Phase index

| # | Phase | Branch | File |
|---|---|---|---|
| 0 | Foundation: repo, tooling, CI, build-time accounts | `phase-00/foundation` | [phase-00](phase-00-foundation.md) |
| 1 | Backend core: auth, roles, profiles, consent, audit | `phase-01/backend-core` | [phase-01](phase-01-backend-core.md) |
| 2 | Frontend shell: PWA, i18n, auth UI, local device preview | `phase-02/frontend-shell` | [phase-02](phase-02-frontend-shell.md) |
| 3 | Offline data & sync engine | `phase-03/sync-engine` | [phase-03](phase-03-sync-engine.md) |
| 4 | **Arogya AI** · Knowledge base, ontology & safety content | `phase-04/ai-knowledge-base` | [phase-04](phase-04-ai-knowledge-base.md) |
| 5 | **Arogya AI** · NLP datasets & hybrid pipeline models | `phase-05/ai-nlp-pipeline` | [phase-05](phase-05-ai-nlp-pipeline.md) |
| 6 | **Arogya AI** · Diabetes screening model | `phase-06/ai-screening-model` | [phase-06](phase-06-ai-screening-model.md) |
| 7 | **Arogya AI** · Client assistant runtime & chat UI | `phase-07/ai-assistant-runtime` | [phase-07](phase-07-ai-assistant-runtime.md) |
| 8 | **Arogya AI** · Online RAG & switchable LLM | `phase-08/ai-rag-llm` | [phase-08](phase-08-ai-rag-llm.md) |
| 9 | **Arogya AI** · Voice input & optional in-browser LLM | `phase-09/ai-voice-webllm` | [phase-09](phase-09-ai-voice-webllm.md) |
| 10 | Nutrition planner | `phase-10/nutrition` | [phase-10](phase-10-nutrition.md) |
| 11 | Doctors, appointments & notifications | `phase-11/appointments` | [phase-11](phase-11-appointments.md) |
| 12 | Telemedicine & signed prescriptions | `phase-12/telemedicine` | [phase-12](phase-12-telemedicine.md) |
| 13 | Facility finder & cost estimation | `phase-13/facility-cost` | [phase-13](phase-13-facility-cost.md) |
| 14 | Integration, records hub & admin console | `phase-14/integration` | [phase-14](phase-14-integration.md) |
| 15 | Hardening & evaluation | `phase-15/hardening` | [phase-15](phase-15-hardening.md) |
| 16 | Deployment (staging + production), release & maintenance | `phase-16/release` | [phase-16](phase-16-release.md) |

Phases are sequential: each branch starts from `main` **after** the previous phase is merged.
