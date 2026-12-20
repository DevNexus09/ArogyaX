# Phase 3 — Offline Data & Sync Engine (FR-08)

**Branch:** `phase-03/sync-engine`
**Goal:** The generic offline-first machinery every later module plugs into: outbox, idempotent push, cursor pull, per-table conflict policies, status UI, client-side encryption at rest.
**Depends on:** Phase 2 merged.
**Exit criteria:** profile + personal notes edit offline → reconnect → synced; duplicate pushes are no-ops; conflicts surfaced; killing the tab mid-sync loses nothing; sensitive Dexie tables encrypted; all of design §7 implemented.

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-03/sync-engine
```

---

### - [ ] Task 3.1 — Server sync core (push/pull, change log, policies)

**🤖 Prompt for Claude Code**
````text
Task 3.1 — backend sync module. Read design §7 carefully; it is the contract.

backend/app/modules/sync/:
- Models: ChangeLog(seq bigserial pk, table_name, row_id uuid, owner_id uuid, op {upsert, delete}, at), ProcessedOp(op_id uuid pk, user_id, result jsonb, at).
- registry.py: SyncPolicy enum {PATIENT_EDITABLE, APPEND_ONLY, CLINICIAN_AUTHORED, SERVER_AUTHORITATIVE}; register_syncable(model, policy, pydantic_schema, visible_to: callable(user)->SQL filter). Registry is how later phases add tables.
- A SQLAlchemy after_flush hook (or explicit service call — pick one, document why) that writes ChangeLog rows for every insert/update/soft-delete of a registered model in the same transaction.
- POST /api/v1/sync/push {ops:[{op_id, table, row_id, op, base_version, payload}]} (max 200 ops):
  per op, in its own savepoint: if op_id in ProcessedOp -> return stored result with status "duplicate";
  authz: user must own the row (owner_id) or create it as owner; CLINICIAN_AUTHORED and SERVER_AUTHORITATIVE tables -> "rejected" for patient writes;
  PATIENT_EDITABLE: if base_version != current version -> "conflict" with server_row; else apply, version+1;
  APPEND_ONLY: insert only (update -> rejected), duplicates by row_id -> "duplicate";
  validate payload with the registered schema; store ProcessedOp; return {op_id, status, row?}.
- GET /api/v1/sync/pull?cursor=<seq>&limit=500 -> {changes:[{table,row}], next_cursor, has_more} filtered by visible_to; soft-deleted rows sent as tombstones.
- Register: patient_profiles (PATIENT_EDITABLE) and a NEW table personal_notes (id, owner_id, title, body, tags[], SyncMixin) as PATIENT_EDITABLE — used for offline case-note preparation (design §8 telemedicine).
Tests first: duplicate op_id; conflict returns server row; append-only update rejected; patient write to clinician table rejected; another user's row rejected; pull pagination and visibility; tombstones; 200-op batch with mixed results is all-or-per-op (per-op savepoints, one bad op doesn't fail others).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test && make be-lint && make api-gen
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(sync): idempotent push, cursor pull, change log and per-table conflict policies"
git push -u origin phase-03/sync-engine
```

---

### - [ ] Task 3.2 — Client outbox & sync engine

**🤖 Prompt for Claude Code**
````text
Task 3.2 — frontend sync engine. Read design §7. Use Dexie from 2.3, API client from 1.6.

src/sync/:
- Dexie version 2 adds: outbox (op_id, table, row_id, op, base_version, payload, status{pending,sent,acked,failed,conflict}, attempts, last_error, created_at), sync_state (key: 'cursor'), conflicts (op_id, table, row_id, local, server, created_at), personal_notes, and a `_sync` meta field convention on synced rows {status: local|pending|synced|failed|conflict}.
- repository.ts: localWrite(table, row) — single Dexie transaction writing the row (status pending, uuid v7 id if new) AND the outbox entry. localDelete(table,id) — tombstone + outbox.
- engine.ts: SyncEngine with start(), stop(), syncNow(): push pending in batches of 100 (marks sent, then acked/conflict/failed per result) → pull until has_more=false → apply changes (server row wins for non-pending rows; for rows with pending local ops, keep local and let push resolve). Exponential backoff with jitter (2s → 5 min cap). Triggers: app start, online event, visibilitychange visible, manual, every 5 min while online. Single-flight lock across tabs via navigator.locks (fallback: BroadcastChannel leader election).
- Crash safety: "sent" ops older than 2 min without ack are reset to pending on start (server idempotency makes resend safe).
- useSyncStatus() hook → {pendingCount, failedCount, conflictCount, lastSyncedAt, syncing}.
Tests (fake-indexeddb + MSW as dev dep for API mocking): write offline then sync; duplicate response handled; conflict moves to conflicts table; failure backoff; crash-recovery resets sent ops; two simulated tabs don't double-push.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make fe-test && make fe-lint
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(sync): client outbox, push/pull engine with backoff, crash recovery and tab lock"
git push
```

---

### - [ ] Task 3.3 — Conflict resolution UI + notes feature + e2e sync tests

**🤖 Prompt for Claude Code**
````text
Task 3.3 — make sync visible and prove it end-to-end.
- Profile page + a new "My notes" page (Records section) read/write via repository.localWrite only.
- StatusChip on every synced item; top-bar sync badge (pending/failed counts) with a "Sync now" button and last-synced time.
- Conflicts page: list conflicts, side-by-side local vs server fields, actions "Keep mine" (re-enqueue with server version as base) / "Use server" / "Merge manually" (notes body editor).
- Playwright e2e against the real local API (Review Focus #4):
  1. Create note offline (context.setOffline(true)) → reload page while offline → note still there with "pending" → go online → becomes "synced" → visible via API.
  2. Same op sent twice (intercept and replay request) → exactly one row on server.
  3. Two browser contexts as the same user edit the same note → second gets conflict → resolve → both converge.
  4. Close the page in the middle of a push (route.abort on the response) → reopen → no loss, no duplicate.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make dev && cd frontend && pnpm test:e2e && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(sync): conflict resolution UI, notes, sync status badge and e2e offline tests"
git push
```

---

### - [ ] Task 3.4 — Client encryption at rest, PIN & idle lock

**🧑 You do first**
- Decide default idle lock timeout (suggest 10 min) and whether PIN is optional (suggested) or mandatory.

**🤖 Prompt for Claude Code**
````text
Task 3.4 — device-loss safeguards. Read design §7 last bullet.
- src/security/crypto.ts: on first login generate AES-GCM 256 data key (WebCrypto). Without PIN: store as non-extractable CryptoKey in Dexie kv. With PIN: derive wrap key via PBKDF2-SHA256 (310,000 iterations, random salt), store the wrapped data key; unwrap on unlock.
- Dexie hooks (creating/reading/updating) encrypt designated fields of sensitive tables: profile, personal_notes, and a registry so later tables (chat_messages, screenings, prescriptions, records) opt in with one line: registerEncryptedFields(table, fields[]). Encrypted value format {iv, ct} base64.
- Lock screen: after idle timeout (owner decides; default 10 min) or app resume after timeout, require PIN (if set) or re-auth when online; offline without PIN → allowed only with cached session (document the trade-off in docs/security/offline-auth.md).
- Logout: delete data key, clear all user tables, clear Cache Storage entries that hold user data (none should exist — assert).
- Settings: set/change/remove PIN.
Tests: round-trip encrypt/decrypt; wrong PIN fails; logout wipes; fields actually stored as ciphertext (read raw via a second Dexie instance without hooks).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make fe-test
# manual: DevTools → Application → IndexedDB → arogyax → personal_notes: body shows {iv, ct}
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(security): AES-GCM encryption of sensitive local data, PIN unlock and idle lock"
git push
```

---

### - [ ] Task 3.5 — Background Sync + sync diagnostics

**🤖 Prompt for Claude Code**
````text
Task 3.5.
- Service worker (src/sw/sw.ts): register a Background Sync tag "arogyax-sync" when outbox has pending ops; on sync event, post a message to open clients to run SyncEngine.syncNow(); if no client is open, do nothing (we do not run auth flows in the SW — document why).
- Diagnostics page under More → "Sync & storage": outbox table (status, attempts, last error), cursor, navigator.storage.estimate() usage/quota, "Request persistent storage" button (navigator.storage.persist()), "Retry failed", "Export debug JSON" (no health text — only ids/statuses).
- Backend: add GET /api/v1/sync/status (server time, latest seq for user) used to show clock skew warning if device clock differs > 5 min (Review Focus #5 groundwork).
Tests for the skew calculation and diagnostics rendering.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(sync): background sync trigger, storage persistence and sync diagnostics page"
git push
```

---

## Finish Phase 3
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 3" && git push
gh pr create --base main --head phase-03/sync-engine --title "Phase 3: Offline data and sync engine" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-03 -m "Phase 3 complete" && git push origin phase-03
```
**Upgrade notes:** Dexie schema v2; new tables change_log, processed_ops, personal_notes. Later phases register tables with `register_syncable(...)` (server) and `registerEncryptedFields(...)` (client).
