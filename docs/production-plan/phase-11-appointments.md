# Phase 11 — Doctors, Appointments & Notifications (FR-05)

**Branch:** `phase-11/appointments`
**Goal:** Verified doctor discovery and transaction-safe booking (book / cancel / reschedule), schedules for doctors, reminders by email + web push + in-app inbox.
**Depends on:** Phase 3 merged.
**Exit criteria:** Concurrency test: N parallel bookings for one slot → exactly 1 confirmed; idempotent retries; reschedule atomic; offline booking requests stay "pending" until server confirms; reminders delivered via cron-triggered job; timezone edge tests green (Review Focus #5).

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-11/appointments
```

---

### - [ ] Task 11.1 — Doctor onboarding & verification

**🧑 You do first**
- Decide the specialty list (e.g. Medicine, Endocrinology, Paediatrics, Gynaecology, Cardiology, Dermatology, ENT, Orthopaedics, Psychiatry, General Practice). Put it in `content/doctors/specialties.json` (bn/en) — Claude Code creates the file format.
- For demos you'll need **synthetic doctors** (clearly marked "Demo") plus your real doctor if they agree to appear.

**🤖 Prompt for Claude Code**
````text
Task 11.1 — doctors module. Read design §5 Doctors, §8, FR-05.
- Doctor(user_id unique, full_name, bmdc_reg_no unique, specialty codes[], qualifications, experience_years, languages[bn,en], bio_bn, bio_en, photo_url, consultation_modes [in_person, online], fee_paisa per mode, chamber: facility_id nullable (Phase 13) or address+lat/lng, status pending|verified|rejected|suspended, verified_by, verified_at, verification_note, is_demo).
- Flow: user registers → "Apply as doctor" form (BMDC no., specialty, documents upload placeholder: store file in S3 via presigned upload — implement storage service app/core/storage.py now: presign_put, presign_get, delete; SeaweedFS locally) → status pending → admin verification page shows a link to BMDC's public search (https://www.bmdc.org.bd/) for manual check → verify/reject with note → role becomes doctor on verify. Audit everything.
- Public search API: GET /api/v1/doctors?specialty=&mode=&q=&district=&max_fee=&available_on=YYYY-MM-DD&sort=fee|experience|next_available, verified only, paginated; GET /api/v1/doctors/{id}.
- Seed CLI `arogyax demo seed-doctors --count 20` (synthetic, is_demo=true, clearly labelled).
- Frontend: doctor application page; admin /admin/doctors verification queue.
Tests: unverified never appears in search; reg no uniqueness; role change on verify; storage presign (moto or SeaweedFS in tests — allowed dev dep moto).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test && make api-gen && make fe-test
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(doctors): doctor applications, admin BMDC verification, search API and S3 storage service"
git push -u origin phase-11/appointments
```

---

### - [ ] Task 11.2 — Availability rules, slot generation & jobs endpoint

**🤖 Prompt for Claude Code**
````text
Task 11.2 — schedules. Read design §8 Appointments, C12, Review Focus #5.
- AvailabilityRule(doctor_id, weekday 0–6, start_local "HH:MM", end_local, slot_minutes 10–60, mode, valid_from, valid_to), AvailabilityException(doctor_id, date, kind closed|extra, start_local?, end_local?, reason).
- Slot(id, doctor_id, start_at UTC, end_at UTC, mode, status open|blocked) UNIQUE(doctor_id, start_at).
- generate_slots(doctor_id, from_date, to_date) — rules interpreted in Asia/Dhaka (zoneinfo), converted to UTC; idempotent (ON CONFLICT DO NOTHING); never deletes slots that have bookings; exceptions block/add.
- Jobs: app/modules/jobs/: POST /api/v1/internal/jobs/run?name=slots|reminders|cleanup protected by header X-Jobs-Secret (JOBS_SECRET, constant-time compare) — idempotent jobs with a job_runs table (name, started, finished, ok, details) and a Postgres advisory lock so overlapping cron calls don't double-run. "slots" job keeps a rolling 30-day window for all verified doctors.
- Doctor API: CRUD own rules/exceptions; preview slots.
Tests: a rule 23:30–00:30 Dhaka creates slots spanning UTC date boundary correctly; DST-free but zoneinfo used; exceptions; idempotent regeneration; job lock prevents parallel run; secret required.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test
curl -X POST -H "X-Jobs-Secret: $JOBS_SECRET" "localhost:8000/api/v1/internal/jobs/run?name=slots"
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(appointments): availability rules, timezone-safe slot generation and secured job runner"
git push
```

---

### - [ ] Task 11.3 — Booking API (transaction-safe)

**🤖 Prompt for Claude Code**
````text
Task 11.3 — booking. Read design §5 Appointments, proposal §4.3 rules.
- Appointment(id, slot_id, doctor_id, patient_id, mode, status requested|confirmed|cancelled_by_patient|cancelled_by_doctor|completed|no_show, reason_text (encrypted at app level? store as text, limited 500 chars), created_at, cancelled_at, rescheduled_from_id, idempotency_key). PARTIAL UNIQUE INDEX on (slot_id) WHERE status IN ('requested','confirmed').
- IdempotencyKey(key, user_id, endpoint, request_hash, response jsonb, created_at) — 24 h retention (cleanup job).
- POST /api/v1/appointments {slot_id, mode, reason} header Idempotency-Key (required, uuid): same key + same body → same response; same key different body → 422. In ONE transaction: SELECT slot FOR UPDATE; check open, in the future (server time — ignore client clock), doctor verified, mode allowed, patient has < 3 active future appointments with this doctor; insert appointment status confirmed (auto-confirm v1; doctor can cancel); unique violation → 409 slot_taken. Audit.
- POST /{id}/cancel (patient: until 2 h before start; doctor: anytime with reason) ; POST /{id}/reschedule {new_slot_id} (atomic: lock both slots in id order to avoid deadlocks; old cancelled with rescheduled_from link; new confirmed; all-or-nothing).
- GET /api/v1/me/appointments?status=&upcoming= ; doctor GET /api/v1/doctor/appointments?date=.
- Register appointments as SERVER_AUTHORITATIVE syncable (pull only) so history works offline; booking REQUESTS created offline are a separate client-side outbox kind "booking_request" sent to POST /appointments when online (Task 11.5).
- Concurrency test (pytest + asyncio.gather with 50 separate sessions/connections): exactly one 201, 49 × 409; idempotent replay test; reschedule race (two patients rescheduling into the same slot) → one wins; deadlock-free under 20 concurrent reschedules.
Tests first.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test     # concurrency tests included
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(appointments): transaction-safe booking, idempotency keys, cancel and atomic reschedule"
git push
```

---

### - [ ] Task 11.4 — Notifications: in-app inbox, email, web push, reminders

**🤖 Claude Code sets up first**
- Generates VAPID keys (`npx web-push generate-vapid-keys`) and writes them into `.env` (staging/prod in Task 16.1) (`VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT=mailto:<project email>`).
- Claude Code runs the jobs locally by hand during the build: `curl -X POST -H "X-Jobs-Secret: $JOBS_SECRET" "http://localhost:8000/api/v1/internal/jobs/run?name=slots"` (and `name=reminders`). The **cron-job.org** schedules are created at deployment (Task 16.1).

**🤖 Prompt for Claude Code**
````text
Task 11.4 — notifications module. Allowed dep: pywebpush. Read design D10.
- Notification(id, user_id, kind, title_bn, title_en, body_bn, body_en, link, read_at, created_at) — SERVER_AUTHORITATIVE syncable (inbox works offline read-only).
- PushSubscription(user_id, endpoint unique, p256dh, auth, user_agent, created_at, last_ok_at, failures). POST/DELETE /api/v1/me/push-subscriptions. 410/404 from push service → delete subscription.
- EmailOutbox(id, to, subject, text, html, status pending|sent|failed, attempts, last_error) — written in the same transaction as the event; sent by the "reminders" job (and an immediate best-effort send after commit). Extend app/core/mailer.py. Templates (bn/en) in backend/app/modules/notifications/templates/ for: booking_confirmed (with .ics attachment), booking_cancelled, booking_rescheduled, reminder_24h, reminder_2h, doctor_verified, prescription_issued (used in Phase 12).
- notify(user, kind, data, channels={inapp, email, push}) respects user notification preferences (settings: per channel on/off) and locale.
- "reminders" job: finds confirmed appointments starting in [24h±10min] and [2h±10min] not yet reminded (reminder_log unique(appointment_id, kind)) → notify.
- SMS: interface SmsSender with NoopSmsSender (logs "sms disabled") — D10.
- Frontend: inbox page + unread badge; settings for channels; push permission prompt only after the user's first booking (not on load); SW push event shows notification and click opens link.
Tests: reminder windows (no duplicates across overlapping cron runs), email outbox retry, push 410 cleanup, preferences respected.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test && make fe-test
# local: book an appointment 2h10m ahead; run reminders job; see Mailpit email + browser push + inbox item
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(notifications): in-app inbox, email outbox with ICS, web push and reminder job"
git push
```

---

### - [ ] Task 11.5 — Patient booking UI (incl. offline booking requests)

**🤖 Prompt for Claude Code**
````text
Task 11.5 — /appointments feature (patient).
- Doctor search page: filters (specialty, mode, fee range, date, district), results cards with verified badge, fee, next available slot; "Demo" badge for is_demo doctors; offline → shows cached last results with banner "Availability may have changed — booking needs internet".
- Doctor profile: bio, modes, fee, calendar of next 14 days → slot chips (Dhaka time, Bangla digits when bn).
- Booking sheet: mode, reason (optional), confirm → POST with Idempotency-Key generated once per attempt (persist key in Dexie so retries reuse it); states: submitting, confirmed (only on server 201), slot_taken (refresh slots), error.
- Offline: "Request booking" stores a booking_request in Dexie outbox kind "booking_request" with the chosen slot and idempotency key; UI shows it under "Pending requests — not confirmed" (StatusChip pending, explicit text); when online the engine submits; result → confirmed or "slot no longer available — choose another" notification. Never show "confirmed" before server 201.
- My appointments: upcoming/past tabs, cancel (with policy message), reschedule (pick new slot → atomic API), add to calendar (.ics download), join button placeholder for online consults (Phase 12).
- Assistant route "appointments" with specialty prefill.
Component tests + Playwright: book online; book offline → pending → online → confirmed; slot taken path (two contexts).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make dev && cd frontend && pnpm test:e2e && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(appointments): doctor search, booking, offline booking requests and appointment management UI"
git push
```

---

### - [ ] Task 11.6 — Doctor schedule & day view UI

**🤖 Prompt for Claude Code**
````text
Task 11.6 — doctor portal (/doctor, RequireRole doctor).
- Schedule editor: weekly rules (add/edit/delete per weekday, slot length, mode), exceptions calendar (close a day, add extra hours), preview of generated slots, "Regenerate" button.
- Today/agenda view: appointments by time with patient name, mode, reason, status; actions cancel (reason required), mark completed/no-show (after start time); link to consultation room (Phase 12).
- Profile & fees edit (re-verification NOT required for fee/bio; required for BMDC/specialty change → status pending).
Component tests + one e2e: doctor creates rule → patient sees slots.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(doctor-portal): schedule editor, exceptions and daily agenda"
git push
```

---

## Finish Phase 11
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 11" && git push
gh pr create --base main --head phase-11/appointments --title "Phase 11: Doctors, appointments and notifications" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-11 -m "Phase 11 complete" && git push origin phase-11
```
