/** Pushes the outbox, then pulls what changed (design §7). One run at a time across all tabs. */
import { api, ApiFailure, unwrap } from "../api/client";
import type { components } from "../api/schema";
import { authStore } from "../auth/session";
import { db, type OutboxRow, type Sealed, type StoredRow } from "../db";
import { withLock } from "../lib/locks";
import { onlineStore } from "../lib/network";
import { createStore } from "../lib/store";
import { assertKeyCurrent, keyStateStore, openValue, sealRow, sealValue } from "../security/crypto";
import { onLocalWrite } from "./repository";
import { isSyncTable, localTable, pickFields, SYNC_TABLES, type SyncTable } from "./tables";

type OpResult = components["schemas"]["OpResult"];
type ServerRow = Record<string, unknown> & {
  id: string;
  version: number;
  updated_at: string;
  deleted_at: string | null;
};

const BATCH_OPS = 100;
const BATCH_BYTES = 700_000; // the API refuses bodies over 1 MB
const PULL_LIMIT = 500;
const BACKOFF_FIRST_MS = 2_000;
const BACKOFF_MAX_MS = 5 * 60_000;
const EVERY_MS = 5 * 60_000;
const AFTER_WRITE_MS = 400;
export const SYNC_TAG = "arogyax-sync";

/** 2 s, 4 s, 8 s … capped at 5 min, each with ±25% jitter so devices do not retry in step. */
export function backoffMs(failures: number, random: () => number = Math.random): number {
  const base = Math.min(BACKOFF_FIRST_MS * 2 ** (failures - 1), BACKOFF_MAX_MS);
  return Math.min(base * (0.75 + random() * 0.5), BACKOFF_MAX_MS);
}

/** Device clock minus server clock, taking the middle of the request as the moment of reading. */
export function clockSkewMs(serverTime: string, sentAt: number, receivedAt: number): number {
  return Math.round((sentAt + receivedAt) / 2 - Date.parse(serverTime));
}

export const syncingStore = createStore<boolean>(false);

export class SyncEngine {
  private stops: (() => void)[] = [];
  private running: Promise<boolean> | null = null;
  private again = false;
  private failures = 0;
  private timer: ReturnType<typeof setTimeout> | undefined;

  start(): void {
    if (this.stops.length) return;
    const soon = () => {
      // While backing off, a new edit does not jump the queue: the retry will carry it.
      if (this.failures > 0) void requestBackgroundSync();
      else this.schedule(AFTER_WRITE_MS);
    };
    const now = () => void this.syncNow();
    const onVisible = () => {
      if (document.visibilityState === "visible") now();
    };
    // The service worker's Background Sync event arrives as a message (src/sw/sw.ts).
    const onMessage = (event: MessageEvent) => {
      if ((event.data as { type?: string } | null)?.type === SYNC_TAG) now();
    };
    document.addEventListener("visibilitychange", onVisible);
    navigator.serviceWorker?.addEventListener("message", onMessage);
    const interval = setInterval(now, EVERY_MS);
    this.stops = [
      onLocalWrite(soon),
      onlineStore.subscribe(() => {
        if (onlineStore.get()) now();
      }),
      () => document.removeEventListener("visibilitychange", onVisible),
      () => navigator.serviceWorker?.removeEventListener("message", onMessage),
      () => clearInterval(interval),
    ];
    now();
  }

  stop(): void {
    for (const stop of this.stops) stop();
    this.stops = [];
    clearTimeout(this.timer);
    this.failures = 0;
  }

  private schedule(ms: number) {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => void this.syncNow(), ms);
  }

  private get canSync() {
    return (
      authStore.get().status === "signedIn" && keyStateStore.get() === "ready" && onlineStore.get()
    );
  }

  /** Resolves true when everything went through. Never throws. */
  async syncNow(): Promise<boolean> {
    if (!this.canSync) {
      void requestBackgroundSync();
      return false;
    }
    if (this.running) {
      this.again = true; // something changed during the run: go round once more
      return this.running;
    }
    clearTimeout(this.timer);
    this.running = this.run().finally(() => {
      this.running = null;
    });
    return this.running;
  }

  private async run(): Promise<boolean> {
    syncingStore.set(true);
    try {
      do {
        this.again = false;
        await withLock("arogyax-sync", async () => {
          await recoverSent();
          await pushAll();
          await pullAll();
        });
      } while (this.again && this.canSync);
      await db.sync_state.put({ key: "lastSyncedAt", value: Date.now() });
      this.failures = 0;
      return true;
    } catch (error) {
      this.failures += 1;
      const retryAfter = error instanceof ApiFailure ? (error.retryAfterMs ?? 0) : 0;
      if (this.stops.length && this.canSync) {
        this.schedule(Math.max(backoffMs(this.failures), retryAfter));
      }
      void requestBackgroundSync();
      return false;
    } finally {
      syncingStore.set(false);
    }
  }
}

export const syncEngine = new SyncEngine();

/** Ask the browser to wake us when the network is back (Chromium only; others use our triggers). */
export async function requestBackgroundSync(): Promise<void> {
  try {
    if (!navigator.serviceWorker) return;
    const waiting = await db.outbox.where("status").anyOf("pending", "sent").count();
    if (!waiting) return;
    const registration = (await navigator.serviceWorker.getRegistration()) as
      (ServiceWorkerRegistration & { sync?: { register(tag: string): Promise<void> } }) | undefined;
    await registration?.sync?.register(SYNC_TAG);
  } catch {
    // Not allowed or not supported: the other triggers still run.
  }
}

// --- push ---------------------------------------------------------------------------------------

const syncTables = () => Object.values(SYNC_TABLES).map((t) => db[t.local]);
const allTables = () => [...syncTables(), db.outbox, db.conflicts, db.sync_state, db.kv];

/**
 * "sent" ops without an answer belong to a run that died (tab killed, network cut). We hold the
 * sync lock, so no live run owns them and there is no need to wait: send them again. The server
 * remembers op ids, so an op that did arrive comes back as "duplicate".
 */
async function recoverSent(): Promise<void> {
  await db.outbox
    .where("status")
    .equals("sent")
    .modify((op) => {
      op.status = "pending";
    });
}

type PushOp = components["schemas"]["SyncOp"];

/** Oldest op of each row only: a later edit needs the version the earlier one will get. */
async function nextBatch(): Promise<PushOp[]> {
  const pending = await db.outbox.where("status").equals("pending").sortBy("op_id");
  const rows = new Set<string>();
  const batch: PushOp[] = [];
  let bytes = 0;
  for (const op of pending) {
    const key = `${op.table}/${op.row_id}`;
    if (rows.has(key)) continue;
    rows.add(key);
    const wire: PushOp = {
      op_id: op.op_id,
      table: op.table,
      row_id: op.row_id,
      op: op.op,
      base_version: op.base_version,
      payload: op.payload && (await openValue("outbox", "payload", op.payload)),
    };
    bytes += new TextEncoder().encode(JSON.stringify(wire)).length;
    if (batch.length && (batch.length >= BATCH_OPS || bytes > BATCH_BYTES)) break;
    batch.push(wire);
  }
  return batch;
}

async function pushAll(): Promise<void> {
  for (;;) {
    const batch = await nextBatch();
    if (!batch.length) return;
    // An op edited since it was read has been replaced under a new op_id: leave it for next time.
    const sending = await db.transaction("rw", db.outbox, db.kv, async () => {
      await assertKeyCurrent();
      const kept: PushOp[] = [];
      for (const op of batch) {
        const row = await db.outbox.get(op.op_id);
        if (row?.status !== "pending") continue;
        await db.outbox.update(op.op_id, { status: "sent", attempts: row.attempts + 1 });
        kept.push(op);
      }
      return kept;
    });
    if (!sending.length) continue;

    let results: OpResult[];
    try {
      results = unwrap(await api.POST("/api/v1/sync/push", { body: { ops: sending } })).results;
      if (results.length !== sending.length) throw new Error("incomplete push answer");
    } catch (error) {
      const reason = error instanceof ApiFailure ? `http_${error.status}` : "network";
      await db.outbox
        .where("op_id")
        .anyOf(sending.map((op) => op.op_id))
        .modify((op) => {
          op.status = "pending";
          op.last_error = reason;
        });
      throw error;
    }
    for (const result of results) await applyResult(result);
  }
}

const sealServerRow = async (table: SyncTable, row: ServerRow): Promise<StoredRow> =>
  ({
    ...(await sealRow(SYNC_TABLES[table].local, pickFields(table, row) as object)),
    id: row.id,
    version: row.version,
    updated_at: row.updated_at,
    deleted_at: row.deleted_at,
    _sync: { status: "synced" },
  }) as StoredRow;

async function applyResult(result: OpResult): Promise<void> {
  const op = await db.outbox.get(result.op_id);
  if (!op || !isSyncTable(op.table)) return;
  const table = op.table;
  const store = localTable(table);
  const serverRow = (result.row ?? null) as ServerRow | null;

  if (result.status === "conflict" && serverRow) {
    const payload = op.payload && (await openValue<object>("outbox", "payload", op.payload));
    await saveConflict(op, table, payload, serverRow);
    return;
  }
  if (result.status === "rejected" || result.status === "conflict") {
    await db.transaction("rw", store, db.outbox, async () => {
      await db.outbox.update(op.op_id, {
        status: "failed",
        last_error: result.reason ?? result.status,
      });
      await store.update(op.row_id, { _sync: { status: "failed" } });
    });
    return;
  }

  // applied, or duplicate (= applied earlier, the answer got lost)
  const sealed = serverRow && (await sealServerRow(table, serverRow));
  await db.transaction("rw", store, db.outbox, db.kv, async () => {
    await assertKeyCurrent();
    await db.outbox.delete(op.op_id);
    const others = await db.outbox.where("[table+row_id]").equals([table, op.row_id]).toArray();
    // An earlier rejected edit is superseded by this one.
    const newer = others.filter((o) => o.status !== "failed");
    await db.outbox.bulkDelete(others.filter((o) => o.status === "failed").map((o) => o.op_id));
    if (newer.length) {
      // Edited again meanwhile: keep the local text, and base the next op on *our* version (not on
      // the current one, which may already include another device's change).
      const version = result.version ?? op.base_version + 1;
      for (const next of newer) await db.outbox.update(next.op_id, { base_version: version });
      await store.update(op.row_id, { version });
    } else if (!sealed || sealed.deleted_at) {
      await store.delete(op.row_id);
    } else {
      await store.put(sealed);
    }
  });
}

async function saveConflict(
  op: OutboxRow,
  table: SyncTable,
  payload: object | null,
  serverRow: ServerRow,
): Promise<void> {
  const store = localTable(table);
  // Edits queued behind this op would conflict too, so the newest one stands for "my version".
  const ops = await db.outbox.where("[table+row_id]").equals([table, op.row_id]).sortBy("op_id");
  const newest = ops.at(-1) ?? op;
  const mine =
    newest.op_id === op.op_id
      ? payload
      : newest.payload && (await openValue<object>("outbox", "payload", newest.payload));
  // A delete carries no text; show what was deleted.
  const text = mine ?? pickFields(table, serverRow);
  const local = await sealValue("conflicts", "local", {
    ...text,
    deleted_at: newest.op === "delete" ? newest.created_at : null,
  });
  const server = await sealValue("conflicts", "server", serverRow);
  await db.transaction("rw", [store, db.outbox, db.conflicts, db.kv], async () => {
    await assertKeyCurrent();
    const current = await db.outbox
      .where("[table+row_id]")
      .equals([table, op.row_id])
      .sortBy("op_id");
    if (current.at(-1)?.op_id !== newest.op_id) {
      // Edited while we were encrypting: send that op next, it will run into the same conflict.
      await db.outbox.delete(op.op_id);
      return;
    }
    await db.outbox.bulkDelete(current.map((o) => o.op_id).filter((id) => id !== op.op_id));
    await db.outbox.update(op.op_id, { status: "conflict", last_error: "conflict" });
    await store.update(op.row_id, { _sync: { status: "conflict" } });
    await db.conflicts.put({
      op_id: op.op_id,
      table,
      row_id: op.row_id,
      local,
      server,
      created_at: new Date().toISOString(),
    });
  });
}

// --- pull ---------------------------------------------------------------------------------------

async function pullAll(): Promise<void> {
  for (;;) {
    const cursor = (await db.sync_state.get("cursor"))?.value ?? 0;
    const page = unwrap(
      await api.GET("/api/v1/sync/pull", { params: { query: { cursor, limit: PULL_LIMIT } } }),
    );
    const changes = await Promise.all(
      page.changes.flatMap((change) => {
        const { table } = change;
        if (!isSyncTable(table)) return []; // written by a newer app version
        const row = change.row as ServerRow;
        return [prepareChange(table, row)];
      }),
    );
    // Rows and cursor move together: a crash in between can neither skip nor half-apply a page.
    await db.transaction("rw", allTables(), async () => {
      await assertKeyCurrent();
      for (const change of changes) await applyChange(change);
      await db.sync_state.put({ key: "cursor", value: page.next_cursor });
    });
    if (!page.has_more) return;
  }
}

interface Change {
  table: SyncTable;
  row: ServerRow;
  sealed: StoredRow;
  sealedServer: Sealed;
}

async function prepareChange(table: SyncTable, row: ServerRow): Promise<Change> {
  return {
    table,
    row,
    sealed: await sealServerRow(table, row),
    sealedServer: await sealValue("conflicts", "server", row),
  };
}

async function applyChange({ table, row, sealed, sealedServer }: Change): Promise<void> {
  const store = localTable(table);
  const { singleton } = SYNC_TABLES[table];
  const byRow = singleton
    ? db.outbox.where("table").equals(table)
    : db.outbox.where("[table+row_id]").equals([table, row.id]);
  if (await byRow.count()) {
    // Local edits win until push settles them. An open conflict should show the newest server copy.
    const conflict = singleton
      ? await db.conflicts.filter((c) => c.table === table).first()
      : await db.conflicts.where("[table+row_id]").equals([table, row.id]).first();
    if (conflict) await db.conflicts.update(conflict.op_id, { server: sealedServer });
    return;
  }
  if (row.deleted_at) await store.delete(row.id);
  else await store.put(sealed);
}

// --- status -------------------------------------------------------------------------------------

/** Asks the server for its time and stores the difference with this device's clock. */
export async function checkClock(): Promise<{ skewMs: number; latestSeq: number }> {
  const sentAt = Date.now();
  const status = unwrap(await api.GET("/api/v1/sync/status"));
  const skewMs = clockSkewMs(status.server_time, sentAt, Date.now());
  await db.sync_state.put({ key: "clockSkewMs", value: skewMs });
  return { skewMs, latestSeq: status.latest_seq };
}
