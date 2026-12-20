# Phase 12 — Telemedicine & Signed Prescriptions (FR-06)

**Branch:** `phase-12/telemedicine`
**Goal:** Secure audio/video consultations tied to confirmed online appointments (own WebRTC + WebSocket signaling + free TURN), consent-scoped record sharing, doctor notes, and Ed25519-signed prescriptions/test requests with PDF + QR verification.
**Depends on:** Phase 11 merged.
**Exit criteria:** Only the appointment's patient and doctor can join, only inside the join window; calls connect across NAT via TURN; audio-only fallback; doctor issues a prescription → patient receives it (synced, offline-readable) → verification page confirms signature; record sharing expires; Playwright two-party e2e green.

> Legal note for the report (proposal ref. BM&DC): prescriptions here are prototype documents; the PDF footer says so.

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-12/telemedicine
```

---

### - [ ] Task 12.1 — Consultation rooms, join authorization, signaling server

**🤖 Prompt for Claude Code**
````text
Task 12.1 — telemed module (backend). Read design D6, §8 Telemedicine.
- Consultation(id, appointment_id unique, status scheduled|live|ended, started_at, ended_at, doctor_joined_at, patient_joined_at) created lazily on first join.
- POST /api/v1/consultations/{appointment_id}/ticket → {ticket (random 32 bytes, single-use, 60 s TTL, stored hashed), ws_url}: allowed only for the appointment's patient or doctor, appointment confirmed + mode online, now within [start − 10 min, end + 30 min] (server time). Audit.
- WS /api/v1/ws/consult/{appointment_id}?ticket=… : validates & consumes ticket; at most one connection per role (new one replaces old — reconnection); relays JSON messages between the two peers: {type: offer|answer|ice|chat|hangup|state|ping}, size ≤ 64 KB, rate-limited (50 msg/s); server never inspects SDP beyond size/type; chat messages persisted as ConsultationMessage (append-only, synced to both later).
- In-memory room registry (single instance; comment `shortcut: in-memory rooms, needs Redis pub/sub if >1 API instance`), heartbeat ping 20 s, idle timeout.
- Status transitions: both joined → live; hangup by doctor or end+30 min → ended.
Tests (starlette TestClient websocket): unauthorized ticket, wrong user, outside window, ticket reuse, relay between two clients, replacement on reconnect, oversized message.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(telemed): consultation rooms, single-use join tickets and WebSocket signaling relay"
git push -u origin phase-12/telemedicine
```

---

### - [ ] Task 12.2 — TURN credentials

**🧑 You do first**
- Add `CF_TURN_KEY_ID` and `CF_TURN_API_TOKEN` to `.env` (key from Task 0.2 — create it now if you skipped it; staging/prod variables in Task 16.1). Optionally create a Metered Open Relay account for the fallback.

**🤖 Prompt for Claude Code**
````text
Task 12.2 — GET /api/v1/consultations/{appointment_id}/ice-servers (same authorization as ticket) → {iceServers:[…], ttl}. Primary: Cloudflare Realtime TURN — call Cloudflare's credential-generation API for the key (read current Cloudflare docs for the exact endpoint and request body; TTL = consultation length + 30 min). Fallback: Metered Open Relay (if configured), then public STUN only (stun:stun.cloudflare.com:3478, stun:stun.l.google.com:19302). Cache per consultation; never log credentials.
Tests with respx mocks: success, Cloudflare failure → fallback, auth.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(telemed): short-lived TURN credentials with Cloudflare primary and fallbacks"
git push
```

---

### - [ ] Task 12.3 — WebRTC call client

**🤖 Prompt for Claude Code**
````text
Task 12.3 — frontend/src/features/consult/. No video SDK — native RTCPeerConnection.
- useConsultation(appointmentId): gets ticket + ICE servers → WS connect → perfect negotiation pattern (doctor = polite peer? choose patient polite; document) → local media (getUserMedia audio+video with constraints 640x480@24fps; audio-only option) → remote stream; ICE restart on connection failure; reconnect WS with a new ticket (exponential backoff) without dropping media if the PC is still connected.
- Pre-call check page: camera/mic selection, preview, mic level, network test (fetch ICE + gather candidates incl. relay → shows "TURN OK").
- Call UI: remote video large, self view small, mute, camera on/off, switch camera (mobile), audio-only toggle (stops video track, saves bandwidth), hang up, connection quality indicator from getStats (RTT, packet loss, bitrate) with auto-suggest audio-only when loss > 10%; in-call chat drawer; timer; screen wake lock while in call.
- States: waiting for other party, connecting, live, reconnecting, ended; offline → page explains that live calls need internet and offers case notes (Task 12.6).
- Accessibility: all controls labelled; captions N/A (document as limitation).
Unit tests for the negotiation state machine with mocked RTCPeerConnection; Playwright two-context e2e using Chrome fake media flags (--use-fake-ui-for-media-stream, --use-fake-device-for-media-stream) asserting both sides reach "live" and chat works.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd frontend && pnpm test:e2e -g consult && cd ..
# real test: two devices on different networks (phone on mobile data + laptop on Wi-Fi) through `make share` (signaling via the tunnel, media via TURN); repeated on staging in Task 16.1
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(consult): WebRTC call client with perfect negotiation, ICE restart, quality and audio-only fallback"
git push
```

---

### - [ ] Task 12.4 — Consent-scoped record sharing

**🤖 Prompt for Claude Code**
````text
Task 12.4 — sharing. Read design §5 Telemed (record_shares), consent record_share.
- RecordShare(id, patient_id, doctor_id, appointment_id, items: [{type: screening|chat_session|personal_note|prescription|upload, id}], expires_at (default appointment end + 7 days, max 30), revoked_at). Requires consent record_share (prompt inline the first time).
- Patient UI: before/during consult "Share with Dr X" picker over their records (screenings, assistant summaries, notes, uploads, previous prescriptions) with expiry choice; list + revoke.
- Doctor API/UI: GET /api/v1/doctor/consultations/{id}/shared → only non-expired, non-revoked items; read-only viewer; every view audited (record.view).
- Sync visibility: extend visible_to for shared items? NO — doctors read via the share API only (keeps sync simple). Document.
Tests: expiry, revoke, other doctor denied, audit on view, consent required.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(consult): consent-scoped time-bounded record sharing with audited doctor access"
git push
```

---

### - [ ] Task 12.5 — Doctor notes, prescriptions, test requests, signing, PDF, verification

**🤖 Claude Code sets up first**
- Adds `arogyax keys generate --out <path>` and runs it to create the signing key **outside the repo**, under `~/.arogyax/` (it becomes a Railway variable, base64, in Task 16.1). **You:** back the key file up in your password manager.

**🤖 Prompt for Claude Code**
````text
Task 12.5 — clinical documents. Read design C11. Allowed deps: cryptography, weasyprint, qrcode.
- Models (CLINICIAN_AUTHORED syncable, visible to the patient + issuing doctor): ConsultationNote(consultation_id, doctor_id, patient_id, subjective, objective, assessment, plan, follow_up_date, version, amended_from_id), Prescription(id, consultation_id, doctor_id, patient_id, items: [{medicine_id? (Phase 13 catalogue, nullable for now), name, strength, form, dose_instructions (doctor-written free text), duration_days, quantity}], advice, issued_at, signature, key_id, status issued|revoked, pdf_key), TestRequest(… items: [{test_id?, name, notes}]). Amendments create a NEW version linked to the old (never edit in place; history preserved — design §7).
- Signing: canonical JSON (sorted keys, no whitespace, UTF-8) of the clinical payload → Ed25519 signature; key_id = sha256(pubkey)[:16]; public keys published at GET /api/v1/keys (supports rotation). CLI `arogyax keys generate`.
- PDF: WeasyPrint HTML template (bn + en labels, Noto Sans Bengali embedded), doctor name + BMDC no., patient name/age/sex, date, items, advice, QR code → https://<frontend>/verify/<prescription_id>?sig=<short>, footer "ArogyaX academic prototype — verify at …". Stored in S3; patient downloads via presigned URL.
- Public verification: GET /api/v1/verify/prescriptions/{id} → {valid, doctor name, BMDC no., issued_at, items summary, revoked} (no patient name). Frontend /verify/:id page.
- Doctor UI in the consultation (side panel): notes editor, prescription builder (free-text medicine for now; autocomplete from catalogue added in Phase 13), test request builder, preview PDF, issue (confirm dialog). Patient gets notify(prescription_issued) + document appears in Records (offline-readable after sync; PDF cached on demand).
- AI separation: the assistant never generates or edits these; add a test that the assistant module cannot import prescriptions service (import-linter style check or simple grep test).
Tests: signature verify/round-trip, tamper → invalid, key rotation, amendment versioning, patient cannot write (sync rejects), PDF renders Bangla (smoke: text extraction contains Bangla string), verification endpoint hides patient data.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test && make fe-test
# local: doctor issues prescription → patient Records shows it → scan QR with phone → verify page "valid"
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(clinical): doctor notes, Ed25519-signed prescriptions and test requests, PDF and verification"
git push
```

---

### - [ ] Task 12.6 — Offline case-note preparation & consultation summaries

**🤖 Prompt for Claude Code**
````text
Task 12.6.
- "Prepare for consultation" page linked from an upcoming online appointment: patient writes case notes (personal_notes with tag "consult:<appointment_id>", works offline, synced), attaches existing records to share (queued share request sent when online), checklist (symptoms, duration, current medicines as user-reported text, questions for doctor). Can import a summary of a previous assistant session (symptom codes, durations, screening result) as editable text.
- After the call: consultation summary card in Records (doctor notes plan/follow-up + prescriptions + test requests) available offline.
- Follow-up: if doctor set follow_up_date, show "Book follow-up" CTA prefilled.
Playwright: prepare notes offline → go online → doctor sees shared notes during consult.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check && cd frontend && pnpm test:e2e && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(consult): offline case-note preparation and post-consultation summaries"
git push
```

---

## Finish Phase 12
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 12" && git push
gh pr create --base main --head phase-12/telemedicine --title "Phase 12: Telemedicine and signed prescriptions" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-12 -m "Phase 12 complete" && git push origin phase-12
```
**Upgrade notes:** new secrets `CF_TURN_*`, prescription signing key; WeasyPrint system libs added to the Dockerfile (pango, harfbuzz, fonts) — check image build time and peak memory during a PDF render (local api container has mem_limit 512m) (0.5 GB budget; over it → render client-side, see ADR-0001).
