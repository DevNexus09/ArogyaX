# ADR-0001 — Hosting map on free tiers (API moves from Hugging Face Spaces to Railway)

## Status
Proposed — becomes Accepted when the owner fills every `TO FILL (owner)` cell below and signs off (decision gate **G0**, Task 16.1 — deployment happens after the build is finished).

## Date
2026-12-19

## Context
- **D4:** hosting must use free tiers only. **C6** fixes the hosting map. This ADR records C6 and the limits we checked for it.
- C6 put the API on **Hugging Face Spaces (Docker, CPU basic, 16 GB RAM)**. It rejected Render because 512 MB RAM was too small for ONNX + embeddings.
- **New fact (2026-12-19):** Hugging Face now requires a paid plan (PRO, about $9/month) to *create* a Docker Space. Only the CPU basic hardware itself is free. That breaks D4 for the API host. The owner has chosen **Railway** for the backend.
- The API's heavy AI does not run on the server. Per **C4**, the assistant pipeline (normalize → NLP ONNX → safety → dialogue → compose) runs in the browser. The server keeps these jobs: auth, sync, content and manifest, hybrid retrieval, the LLM adapter (remote HTTP calls), appointments, notifications, WebRTC signaling, Ed25519-signed prescriptions (WeasyPrint PDF), OCR (Tesseract, online only), admin and jobs. Only **query embeddings**, **OCR** and **PDF rendering** use much RAM.

## Options

### Option A — Railway Free plan *(chosen)*
- Pros: deploys Docker straight from GitHub; supports WebSockets; no card needed for the trial; owner preference.
- Cons: **0.5 GB RAM / 1 vCPU per service**; small monthly usage credit (sources disagree: $1 or $5); services sleep when idle. Usage beyond the credit is billed, and keeping a service always on costs more than the credit.
- Cost: $0 while inside the credit.

### Option B — Railway Hobby
- Pros: same platform, more RAM, no sleeping.
- Cons: about $5/month subscription. **Violates D4.**

### Option C — Oracle Cloud Always Free (ARM VM)
- Pros: up to 4 OCPU / 24 GB RAM, so the original C6 workload fits unchanged (Docker Compose on a VM).
- Cons: card verification at sign-up; account approval is unreliable; we manage the VM ourselves (OS patches, TLS, restarts).

### Option D — Google Cloud Run free tier
- Pros: memory can be set to several GB; scales to zero; supports WebSockets.
- Cons: card required; cold starts reload models; 60-minute request limit (a problem for long telemedicine calls); billing goes past free once you exceed the free usage limits.

### Option E — Hugging Face Spaces PRO
- Pros: no design changes.
- Cons: about $9/month. **Violates D4.**

## Decision
**Option A — Railway Free plan** for the API (staging and production). Everything else in C6 is unchanged.

To fit 0.5 GB, the server keeps to this **RAM budget**:
1. No in-process ML model loads at startup. The server never runs the NLP ONNX model (it was never on the critical path, per C4).
2. **Query embeddings for hybrid search are not computed in the API process by default.** Server retrieval falls back to Postgres FTS only. Task 8.2 (G5) decides how dense retrieval gets a query vector: the client sends it when its embedding model is downloaded, or a free hosted embedding API is used. That decision gets its own ADR (ADR-0004).
3. **OCR (Tesseract) is behind a feature flag.** If it does not fit in memory, it is decided at Task 13.3 (G10 / ADR-0009).
4. WeasyPrint PDF rendering is measured in Phase 12. If peak RSS exceeds the budget, the PDF is rendered client-side and the server keeps signing it.

**Fallback:** if measured RSS or the credit does not hold, move to **Option C (Oracle Always Free)** with a new ADR that supersedes this one.

## Free-tier limits as checked on 2026-12-19

| Provider | Service | Limit | Our expected usage | Risk | Mitigation |
|---|---|---|---|---|---|
| Cloudflare Pages | PWA hosting | TO FILL (owner) | Static PWA, a few builds/day | Low | Path-filtered deploys |
| **Railway (Free plan)** | API (Docker), staging + prod | TO FILL (owner) — reported: 0.5 GB RAM, 1 vCPU, 1 replica per service, small monthly credit ($1 or $5, unconfirmed), sleeps when idle | FastAPI + asyncpg, ~250–400 MB RSS target; low traffic | **High**: RAM cap, credit running out, cold start after sleep | RAM budget above; memory checked in Railway Metrics after each staging deploy; Oracle fallback |
| Hugging Face Hub | Public model repo + content packs | TO FILL (owner) | A few ONNX models (≤ 130 MB each) + JSON packs | Low | sha256-verified downloads, client caches |
| Neon | Postgres 17 + pgvector, staging + prod branches | TO FILL (owner) | Small DB (< 0.5 GB), bursty | Medium: autosuspend cold connect, compute-hour cap | Retry on connect; pooled URL for app, direct URL for migrations |
| Cloudflare R2 / Supabase Storage | S3-compatible files (prescriptions, uploads) | TO FILL (owner) | < 1 GB | Low | Upload size limits |
| Cloudflare Realtime TURN | WebRTC relay | TO FILL (owner) | Few short calls/day | Medium | Fallback to Metered Open Relay |
| Metered Open Relay (fallback) | WebRTC relay | TO FILL (owner) | Fallback only | Medium | Second in TURN order |
| Brevo | Transactional email | TO FILL (owner) | Reminders + verification mails | Low | Email outbox + retries; web push + in-app inbox |
| Google AI Studio (Gemini API) | Cloud LLM routes 1 and 3 (`gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`) | TO FILL (owner) | Online RAG answers, extraction | Medium: rate limits; free tier may use prompts for training | Route chain fallback; PII scrub |
| OpenRouter | Cloud LLM route 2 (`nvidia/nemotron-3.5-super-vl:free`) | TO FILL (owner) | Fallback LLM | Medium: free-model rate limits, may log prompts | Route chain fallback; PII scrub |
| Groq | Whisper voice transcription only | TO FILL (owner) | Online voice turns (consent `voice_server`) | Medium: rate limits | Typed input fallback |
| cron-job.org | Authenticated job endpoint pings | TO FILL (owner) | A few jobs (slots, reminders) | Low | Idempotent jobs |
| GitHub Actions | CI (private repo minutes) | TO FILL (owner) | Path-filtered jobs per PR | Medium | Path filters, caching |

## Mitigations
- **Railway sleep / cold start:** jobs come in through cron-job.org on schedule, which also wakes the service when needed. Do **not** ping just to keep it warm: on Railway an always-on service uses up the usage credit, unlike on HF Spaces. The client shows a "waking server" state and retries `/health`. Open telemedicine WebSockets keep the service awake for the call.
- **RAM cap:** no model loads at startup; heavy features (OCR, server embeddings) are behind flags; peak memory checked in Railway Metrics after each staging deploy.
- **Path-filtered CI** keeps GitHub Actions minutes low.
- **Neon autosuspend tolerance:** retry on connect with backoff; pooled connection string for the app (asyncpg statement caches disabled), direct string for Alembic.
- **TURN fallback order:** Cloudflare Realtime TURN → Metered Open Relay.
- **LLM fallback order:** admin-set primary mode (self-hosted Ollama-via-Tunnel or the cloud route chain from `LLM_ANSWER_ROUTES`: Gemini → OpenRouter → Gemini), the other mode as fallback, health-probed with a circuit breaker per route; if every route fails, templates.

## Consequences
- `00-design.md` C6 is updated: API → Railway (Free plan), with the RAM budget.
- Phase files updated to Railway on 2026-12-19:
  - `phase-00-foundation.md` Task 0.2 (Railway project + tokens instead of Spaces; `DATABASE_URL_DIRECT`) and Task 0.3 (`$PORT`, pooled-URL-safe asyncpg, Alembic on the direct URL).
  - `phase-16-release.md` Task 16.1 (deploy accounts, limits check, `backend/railway.json`, `railway up` staging workflow) and Task 16.2 (prod deploy via `railway up`, no keep-warm ping).
  - `phase-02-frontend-shell.md` Task 2.5 is now a local device preview (`make share`); `phase-08`, `phase-12` keep secrets in local `.env` until Task 16.1.
- **Deployment is deferred to Phase 16 (owner decision, 2026-12-20).** Free-tier problems are no longer caught early by a Phase 2 staging deploy. To compensate, the local `api` container runs with `mem_limit: 512m` (Task 0.3), so the RAM budget is enforced during the whole build.
- Task 8.2 (G5) must also decide where query embeddings are computed. Task 13.3 (G10) must check that OCR fits in memory.
- HF Hub stays as the free model/content-pack host. Only Spaces is dropped.
- Revisit this ADR if Railway's free plan changes, or if measured RSS exceeds 0.5 GB.

## Owner sign-off
- [ ] Approved by owner — name, date
