# Phase 15 — Hardening & Evaluation (proposal §9 + Phase 5 of the proposal's plan)

**Branch:** `phase-15/hardening`
**Goal:** Prove the non-functional requirements: security, offline/sync durability, booking concurrency, performance, accessibility — and produce the evaluation report with every metric the proposal promises.
**Depends on:** Phase 14 merged.
**Exit criteria:** Security checklist complete with zero open high findings; chaos sync suite green; load test zero double-bookings; Lighthouse budgets met; real-device test matrix filled; `docs/evaluation/REPORT.md` complete → release go/no-go (gate G11).

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-15/hardening
```

---

### - [ ] Task 15.1 — Security review & authorization matrix tests

**🤖 Prompt for Claude Code**
````text
Task 15.1 — security. Allowed dev deps: bandit, pip-audit, semgrep (CI only), gitleaks (CI action).
- docs/security/asvs-l1-checklist.md: walk OWASP ASVS 4.0 Level 1 sections relevant to us; mark each Pass / Fail / N/A with evidence (file:line or test name). Fix every Fail in this task or list it with severity for owner decision.
- Automated authorization matrix test: introspect every FastAPI route; for each role (anon, patient A, patient B, doctor (unrelated), doctor (assigned), reviewer, facility_admin, admin) assert expected status from a declarative table docs/security/authz-matrix.md → tests fail on any undeclared route (new routes must be declared).
- IDOR tests: patient B cannot read/modify patient A's profile, notes, chats, screenings, appointments, documents, estimates, shares, exports (via REST and via sync push/pull).
- Frontend: strict CSP via Cloudflare _headers (default-src 'self'; connect-src API + HF Hub + TURN/WS; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; img-src 'self' data: blob: tile server), no inline scripts; Trusted Types where feasible; verify no secrets in the built bundle.
- CI: bandit, pip-audit, pnpm audit --prod (high+), gitleaks, semgrep p/owasp-top-ten — fail on high.
- Upload fuzz: malformed PDFs/images corpus (generated) never crash the API (timeouts, size limits).
END-OF-TASK REPORT with findings table.
````

**✅ Verify (Claude Code runs these)**
```bash
make check
```
Review the findings table; decide on any item marked "owner decision".

**🔀 Git**
```bash
git add -A
git commit -m "test(security): ASVS L1 checklist, route authorization matrix, IDOR tests, CSP and security scanners"
git push -u origin phase-15/hardening
```

---

### - [ ] Task 15.2 — Sync & offline chaos suite

**🤖 Prompt for Claude Code**
````text
Task 15.2 — durability (Review Focus #3, #4, #5). Playwright + API-level tests:
- Kill mid-push (page.close during request) × 20 randomized runs → no loss, no duplicates (compare server rows vs local).
- Network flapping (toggle offline every 300 ms while writing 100 notes) → eventually consistent.
- Duplicate op storms (replay each push 3×) → idempotent.
- Device clock skew (override Date in page by ±6 h) → booking times correct (server time), skew warning shown, sync unaffected.
- Storage quota exhaustion (emulate via CDP Storage.overrideQuotaForOrigin small quota) → app usable, AI download fails gracefully, writes surface an error and nothing corrupts.
- Restart recovery: close browser with pending outbox → reopen offline → data present → online → syncs.
- Two devices conflict on profile + meal plan → conflict UI → resolution converges.
- Upgrade path: Dexie schema migrations from v1 → current with seeded old data (fixture DB dumps per version) → no data loss.
Results → docs/evaluation/sync_chaos.md (runs, pass/fail, counts).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make dev && cd frontend && pnpm test:e2e -g chaos && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "test(sync): offline chaos suite for kills, flapping, duplicates, clock skew, quota and migrations"
git push
```

---

### - [ ] Task 15.3 — Booking concurrency & API load test

**🤖 Prompt for Claude Code**
````text
Task 15.3 — load. Allowed dev dep: locust (in backend dev group) or k6 script (no install in repo; document) — prefer locust.
- Scenario A: 200 virtual users hammer 5 slots (book with unique idempotency keys) → assert exactly 5 confirmed in DB, all others 409, no 5xx.
- Scenario B: mixed realistic traffic (search doctors, manifest, sync push/pull, assistant /answer mocked LLM, cost estimate) at 20 rps for 5 min against local docker (the low-rate staging run happens in Task 16.1) → p95 latencies, error rate.
- Scenario C: 30 concurrent reschedules across overlapping slots → no deadlocks (pg_stat_activity check), invariants hold.
Report docs/evaluation/load_concurrency.md with numbers and the DB invariant query results.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd backend && uv run locust -f tests/load/locustfile.py --headless -u 200 -r 50 -t 2m --host http://localhost:8000 && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "test(load): booking concurrency and mixed API load tests with invariant checks"
git push
```

---

### - [ ] Task 15.4 — Performance, accessibility & real-device matrix

**🧑 You do first (manual)**
- Gather devices: 1 low-end Android (≤3 GB RAM), 1 mid-range Android, 1 iPhone (if available), 1 laptop. Fill the device matrix the task creates (install PWA, AI download time, assistant latency, ASR, call quality, offline restart).

**🤖 Prompt for Claude Code**
````text
Task 15.4 — performance & a11y.
- Lighthouse CI (@lhci/cli dev dep) in the frontend CI job on built preview: budgets Performance ≥ 85 (mobile), Accessibility ≥ 95, Best Practices ≥ 90, PWA installable; bundle budgets: initial JS ≤ 250 KB gzip, shell total ≤ 2 MB (design §9); fail CI on regression.
- Code-split every feature route; workers & ONNX/WASM loaded only on assistant/voice pages; font subsetting for Noto Sans Bengali if large.
- axe-core Playwright checks on every main page (zero serious/critical violations); keyboard-only walkthrough test of the 5-step journey.
- Assistant latency instrumentation (performance.mark per pipeline stage) exported in diagnostics to fill the device matrix.
- docs/evaluation/device_matrix.md template: device, OS/browser, RAM, install OK, AI pack download time, NLP p95, end-to-end turn p95 (target ≤ 800 ms offline), screening latency, offline ASR RTF/supported, WebLLM supported, call quality notes, offline restart OK.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check
```
Fill `device_matrix.md` from your real devices (Diagnostics page shows the numbers).

**🔀 Git**
```bash
git add -A
git commit -m "perf(frontend): Lighthouse CI budgets, code splitting, axe checks and device test matrix"
git push
```

---

### - [ ] Task 15.5 — Evaluation report & release go/no-go (decision gate G11)

**🤖 Prompt for Claude Code**
````text
Task 15.5 — docs/evaluation/REPORT.md compiling (with links to source reports, regenerating where scripts exist):
| Area (proposal §9) | Metric | Result | Target | Pass? |
- Voice: WER/CER per subset, latency, transcription correction rate (from device diagnostics exports the owner provides).
- Multilingual NLP: symptom extraction F1, intent accuracy, negation, code-mix (per bucket), ablation.
- Risk screening: precision, recall, sensitivity, specificity, calibration (Brier/ECE), danger-sign tests (safety fixtures: 100% pass).
- RAG/LLM: hit@5, MRR, guardrail pass, fallback rate, doctor faithfulness ratings per provider.
- Nutrition: constraint satisfaction, budget adherence, validity.
- Booking: duplicate confirmed slots (must be 0), cancel/reschedule reliability.
- Telemedicine: authorized access tests, session success rate from manual call log (owner fills docs/evaluation/call_log.md: 10+ test calls across networks).
- Document/cost: extraction accuracy, matching accuracy, sum correctness (tests), price-source coverage %.
- Sync: lost/duplicate records (0), retries, conflict resolution, restart recovery.
- Security: ASVS summary, open findings.
- Performance/a11y: Lighthouse, device matrix.
Plus: Limitations (dataset biases, synthetic NLP training data, Dhaka-only prices, offline ASR device limits, academic prototype), Ethics (WHO AI ethics principles mapping), Future work.
Mark every target Pass/Fail honestly; for Fails, propose remediation or explicit acceptance.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
- Read the report fully. For each **Fail**: fix now (new task in this phase) or accept in writing in the report. Then decide **go / no-go** for release and write it at the top of REPORT.md.

**🔀 Git**
```bash
git add -A
git commit -m "docs(evaluation): consolidated evaluation report and release decision"
git push
```

---

## Finish Phase 15
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 15" && git push
gh pr create --base main --head phase-15/hardening --title "Phase 15: Hardening and evaluation" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-15 -m "Phase 15 complete: release candidate" && git push origin phase-15
```
