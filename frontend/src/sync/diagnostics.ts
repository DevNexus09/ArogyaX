import { db } from "../db";

/** For bug reports. Built field by field, so no payload or other health text can slip in. */
export async function debugExport() {
  const [outbox, conflicts, state] = await Promise.all([
    db.outbox.toArray(),
    db.conflicts.toArray(),
    db.sync_state.toArray(),
  ]);
  return {
    exported_at: new Date().toISOString(),
    online: navigator.onLine,
    state: Object.fromEntries(state.map((s) => [s.key, s.value])),
    outbox: outbox.map((o) => ({
      op_id: o.op_id,
      table: o.table,
      row_id: o.row_id,
      op: o.op,
      base_version: o.base_version,
      status: o.status,
      attempts: o.attempts,
      last_error: o.last_error,
      created_at: o.created_at,
    })),
    conflicts: conflicts.map((c) => ({
      op_id: c.op_id,
      table: c.table,
      row_id: c.row_id,
      created_at: c.created_at,
    })),
  };
}
