# Phase 14 — Integration, Records Hub & Admin Console (FR-09 + patient journey)

**Branch:** `phase-14/integration`
**Goal:** Connect the five modules into the proposal's single patient journey, give patients one records hub and privacy controls, and finish the admin console (users, content, models, LLM, prices, feedback queue, audit).
**Depends on:** Phases 7–13 merged.
**Exit criteria:** The 5-step journey from proposal §7 runs end-to-end without manual URL typing; records hub shows every record type with sync status; data export + account deletion work; admin can publish/rollback content packs and models; NLP feedback queue exports a dataset for retraining.

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-14/integration
```

---

### - [ ] Task 14.1 — Home dashboard & cross-module journey links

**🤖 Prompt for Claude Code**
````text
Task 14.1 — journey wiring. Read proposal §7 "Typical journey" (5 steps) and design §8.
- Home dashboard: greeting, big "Talk to Arogya AI" (voice + text), next appointment card (join button when in window), recent screening result, active meal plan, pending sync/conflict summary, offline status, quick actions (Find doctor, Upload prescription, Meal plan).
- Journey links:
  1. Assistant screening result → "Book a doctor" prefilled specialty + attaches a share draft of the screening (patient confirms sharing in 12.4 flow).
  2. Booking confirmed → "Prepare for consultation" (12.6).
  3. Prescription/test request issued → "Estimate costs" (13.5 import path, no OCR).
  4. Cost estimate → facility directions/call.
  5. Records → "Make a meal plan" (general nutrition; never condition-specific).
- Assistant routes (route actions from 7.3) now land on the real pages with params.
- Playwright "golden journey" e2e across all modules with demo doctor + seeded catalogue.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make dev && cd frontend && pnpm test:e2e -g journey && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(app): home dashboard and end-to-end patient journey across all modules"
git push -u origin phase-14/integration
```

---

### - [ ] Task 14.2 — Records hub, data export & account deletion

**🧑 You do first**
- Decide retention rules for deleted accounts (suggest: immediate soft delete + hard delete after 30 days; clinician-authored records retained in anonymised audit form only if your supervisor requires — note it in the PR).

**🤖 Prompt for Claude Code**
````text
Task 14.2 — records & privacy.
- /records hub: tabs Screenings, Conversations, Consultations (notes + prescriptions + test requests), Documents & estimates, Meal plans, My notes; each item shows StatusChip, date, source module; search/filter; all readable offline.
- Data export: POST /api/v1/me/export → background (in-request for small scale) ZIP with JSON per table + PDFs, presigned download link, emailed notice; client-side "Export from this device" JSON alternative offline.
- Account deletion: POST /api/v1/me/delete (re-auth required) → status deletion_pending, sessions revoked, push subs removed; job "cleanup" hard-deletes after the retention window per the owner's rule (documented in docs/security/data-retention.md); doctors with future appointments must cancel first.
- Consent management page listing all consents with history and revoke (revoking online_ai immediately switches assistant to offline; revoking record_share revokes active shares).
Tests: export contains all user tables and nothing from other users; deletion job; consent revocation side-effects.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(privacy): records hub, data export, account deletion with retention job and consent management"
git push
```

---

### - [ ] Task 14.3 — Admin console consolidation

**🤖 Prompt for Claude Code**
````text
Task 14.3 — /admin console (role admin; reviewer sees only Review).
- Dashboard: counts (users by role, pending doctor verifications, content items awaiting review, stale prices, failed jobs, LLM health), recent audit events.
- Content packs: list versions, build from approved content (calls build-pack), publish, retire/rollback (manifest points to previous) — confirm dialogs; embedding re-index trigger after publish.
- Models: registry list (from 5.9), publish/retire/rollback with metrics shown; rollback = manifest serves previous version, clients swap on next check (7.1 handles downgrade).
- Jobs: last runs, run now (slots/reminders/cleanup).
- Audit viewer (1.4 API) with filters and CSV export.
- Prices/facilities/catalogue CSV upload pages already exist — link them; add "stale price" report.
- NLP feedback queue: messages users flagged (thumbs down or corrected) with research_feedback consent — shows text, predicted analysis, lets admin label the correct intent/entities (reuse label schema from 5.2) → export JSONL `ml/data/feedback/feedback_<date>.jsonl` for the retraining playbook (Phase 16). Feedback text is stored only with consent; delete-on-request honoured.
Tests: role gating for every admin route; rollback manifest behaviour; feedback export schema matches ml labeling schema (contract test against a fixture).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(admin): consolidated admin console with content/model publish and rollback, jobs and feedback queue"
git push
```

---

### - [ ] Task 14.4 — UX polish pass & bilingual content review

**🧑 You do first**
- Use the whole app for a day in Bangla on your phone. Write every confusing label/flow in `docs/ux/polish-notes.md`.
- Ask 2–3 non-technical people (ideally older family members) to try: "describe a symptom", "book a doctor", "check a prescription cost". Note where they got stuck.

**🤖 Prompt for Claude Code**
````text
Task 14.4 — apply docs/ux/polish-notes.md. Rules: change UI copy only via i18n files (bn + en), keep components consistent, no new features. Also: audit all bn strings for consistency of terms (one glossary docs/ux/glossary.md: e.g. appointment = অ্যাপয়েন্টমেন্ট vs সাক্ষাৎ — pick one each), empty states for every list, loading skeletons, error messages actionable in plain Bangla. Report each note → change.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check
```

**🔀 Git**
```bash
git add -A
git commit -m "fix(ux): bilingual copy glossary, empty/loading/error states from usability notes"
git push
```

---

## Finish Phase 14
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 14" && git push
gh pr create --base main --head phase-14/integration --title "Phase 14: Integration, records hub and admin console" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-14 -m "Phase 14 complete: feature complete" && git push origin phase-14
```
