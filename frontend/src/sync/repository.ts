/** The only way app code writes synced data: row + outbox entry in one IndexedDB transaction. */
import { db, type ConflictRow, type OutboxRow, type StoredRow, type SyncStatus } from "../db";
import { uuid7 } from "../lib/uuid7";
import { assertKeyCurrent, openRow, openValue, sealRow, sealValue } from "../security/crypto";
import {
  localTable,
  pickFields,
  sameFields,
  SYNC_TABLES,
  type Row,
  type SyncFields,
  type SyncTable,
} from "./tables";

const listeners = new Set<() => void>();
/** The sync engine listens, so an edit goes out soon after it is made. */
export function onLocalWrite(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
const notify = () => listeners.forEach((listener) => listener());

export async function readRow<T extends SyncTable>(table: T, id: string) {
  const raw = await localTable(table).get(id);
  return raw ? openRow<Row<T>>(SYNC_TABLES[table].local, raw) : undefined;
}

/** Decrypted, not deleted, newest change first. */
export async function readRows<T extends SyncTable>(table: T): Promise<Row<T>[]> {
  const raw = (await localTable(table).toArray()).filter((r) => !r.deleted_at);
  const rows = await Promise.all(raw.map((r) => openRow<Row<T>>(SYNC_TABLES[table].local, r)));
  return rows.sort((a, b) => b.updated_at.localeCompare(a.updated_at));
}

const opsFor = (table: string, rowId: string) =>
  db.outbox.where("[table+row_id]").equals([table, rowId]).sortBy("op_id");

/**
 * An op the server has certainly not applied can be rewritten in place. Once it may have arrived
 * (sent, or retried after a lost answer) a new edit needs its own op.
 */
const neverApplied = (op: OutboxRow) =>
  op.status === "failed" || (op.status === "pending" && op.attempts === 0);

const writeTables = (table: SyncTable) => [localTable(table), db.outbox, db.conflicts, db.kv];

function newOp(
  table: SyncTable,
  rowId: string,
  op: OutboxRow["op"],
  baseVersion: number,
  payload: OutboxRow["payload"],
): OutboxRow {
  return {
    op_id: uuid7(),
    table,
    row_id: rowId,
    op,
    base_version: baseVersion,
    payload,
    status: "pending",
    attempts: 0,
    last_error: null,
    created_at: new Date().toISOString(),
  };
}

/** Queue one change, folding it into an op for the same row that has not left the device yet. */
async function enqueue(next: OutboxRow): Promise<void> {
  const last = (await opsFor(next.table, next.row_id)).at(-1);
  if (last && neverApplied(last)) {
    await db.outbox.delete(last.op_id);
    next.base_version = last.base_version;
  }
  await db.outbox.add(next);
}

/**
 * Save locally (status "pending") and queue it for sync. Returns the row id.
 *
 * `seen` is the row as it was when the user started editing. If a pull changed it meanwhile, the
 * edit keeps the old base version, so the server reports a conflict instead of the other device's
 * change being silently overwritten.
 */
export async function localWrite<T extends SyncTable>(
  table: T,
  input: Partial<SyncFields[T]> & { id?: string },
  { seen }: { seen?: Row<T> } = {},
): Promise<string> {
  const id = input.id ?? uuid7();
  const store = localTable(table);
  const before = await readRow(table, id);
  const fields = pickFields(table, { ...before, ...input });
  const sealed = await sealRow(SYNC_TABLES[table].local, fields as object);
  const payload = await sealValue("outbox", "payload", fields);
  const conflictLocal = await sealValue("conflicts", "local", { ...fields, deleted_at: null });
  const changedElsewhere =
    seen && seen.version !== (before?.version ?? 0) && !(before && sameFields(table, before, seen));

  const saved = await db.transaction("rw", writeTables(table), async () => {
    await assertKeyCurrent();
    const row = await store.get(id);
    // Sync or another tab wrote the row while we were encrypting: `before` is out of date.
    if (row?.version !== before?.version || row?.updated_at !== before?.updated_at) return false;
    const version = changedElsewhere ? seen.version : (row?.version ?? 0);
    const conflict = await db.conflicts.where("[table+row_id]").equals([table, id]).first();
    const status: SyncStatus = conflict ? "conflict" : "pending";
    await store.put({
      ...sealed,
      id,
      version,
      updated_at: new Date().toISOString(),
      deleted_at: null,
      _sync: { status },
    } as StoredRow);
    // While a conflict is open the edit only updates "my version"; resolving it queues the op.
    if (conflict) await db.conflicts.update(conflict.op_id, { local: conflictLocal });
    else await enqueue(newOp(table, id, "upsert", version, payload));
    return true;
  });
  if (!saved) return localWrite(table, { ...input, id }, { seen });
  notify();
  return id;
}

/** Marks the row deleted and queues the delete. The row goes away once the server has it. */
export async function localDelete(table: SyncTable, id: string): Promise<void> {
  const store = localTable(table);
  await db.transaction("rw", writeTables(table), async () => {
    const row = await store.get(id);
    if (!row) return;
    const ops = await opsFor(table, id);
    if (row.version === 0 && ops.every(neverApplied)) {
      // The server never heard of it: nothing to tell.
      await db.outbox.bulkDelete(ops.map((o) => o.op_id));
      await store.delete(id);
      return;
    }
    const conflict = await db.conflicts.where("[table+row_id]").equals([table, id]).first();
    if (conflict) return; // resolve the conflict first
    await store.update(id, {
      deleted_at: new Date().toISOString(),
      _sync: { status: "pending" },
    });
    await enqueue(newOp(table, id, "delete", row.version, null));
  });
  notify();
}

export async function retryFailed(): Promise<void> {
  await db.transaction("rw", db.outbox, db.profile, db.personal_notes, async () => {
    for (const op of await db.outbox.where("status").equals("failed").toArray()) {
      await db.outbox.update(op.op_id, { status: "pending", attempts: 0, last_error: null });
      await localTable(op.table as SyncTable).update(op.row_id, { _sync: { status: "pending" } });
    }
  });
  notify();
}

// --- conflicts ----------------------------------------------------------------------------------

type Side<T extends SyncTable> = SyncFields[T] & { deleted_at: string | null };
export interface Conflict<T extends SyncTable = SyncTable> {
  op_id: string;
  table: T;
  row_id: string;
  created_at: string;
  local: Side<T>;
  server: Side<T> & { id: string; version: number; updated_at: string };
}

async function openConflict(row: ConflictRow): Promise<Conflict> {
  return {
    op_id: row.op_id,
    table: row.table as SyncTable,
    row_id: row.row_id,
    created_at: row.created_at,
    local: await openValue("conflicts", "local", row.local),
    server: await openValue("conflicts", "server", row.server),
  };
}

export async function readConflicts(): Promise<Conflict[]> {
  return Promise.all((await db.conflicts.toArray()).map(openConflict));
}

export type Resolution =
  | { kind: "mine" }
  | { kind: "server" }
  | { kind: "merge"; fields: Partial<NonNullable<SyncFields[SyncTable]>> };

export async function resolveConflict(conflict: Conflict, choice: Resolution): Promise<void> {
  const { table, server } = conflict;
  const store = localTable(table);
  const localName = SYNC_TABLES[table].local;
  const deleting = choice.kind === "mine" && conflict.local.deleted_at !== null;
  const fields =
    choice.kind === "server"
      ? pickFields(table, server)
      : pickFields(table, {
          ...conflict.local,
          ...(choice.kind === "merge" ? choice.fields : {}),
        });
  const sealed = await sealRow(localName, fields as object);
  const payload = deleting ? null : await sealValue("outbox", "payload", fields);

  await db.transaction("rw", writeTables(table), async () => {
    await assertKeyCurrent();
    await db.conflicts.delete(conflict.op_id);
    await db.outbox.where("[table+row_id]").equals([table, conflict.row_id]).delete();
    // A profile created on two devices has two ids; the server's one wins.
    if (server.id !== conflict.row_id) await store.delete(conflict.row_id);
    if (choice.kind === "server" && server.deleted_at) {
      await store.delete(server.id);
      return;
    }
    await store.put({
      ...sealed,
      id: server.id,
      version: server.version,
      updated_at: choice.kind === "server" ? server.updated_at : new Date().toISOString(),
      deleted_at: deleting ? conflict.local.deleted_at : null,
      _sync: { status: choice.kind === "server" ? "synced" : "pending" },
    } as StoredRow);
    if (choice.kind !== "server") {
      await db.outbox.add(
        newOp(table, server.id, deleting ? "delete" : "upsert", server.version, payload),
      );
    }
  });
  notify();
}
