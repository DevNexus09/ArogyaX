import Dexie, { type EntityTable } from "dexie";

import type { components } from "../api/schema";

export type User = components["schemas"]["UserOut"];

/** AES-GCM ciphertext as stored in IndexedDB (src/security/crypto.ts). */
export interface Sealed {
  iv: string;
  ct: string;
}

export interface KvRow {
  key: string;
  value: unknown;
}

export interface SessionRow {
  id: "current";
  user: User;
  /** null once the server refused it: the data stays, but the user has to log in again. */
  refreshToken: Sealed | null;
  /** Id of a refresh that was sent and not answered yet; the repeat must carry the same one. */
  refreshId?: string;
  deviceLabel: string;
  lastOnlineAt: string;
}

export type SyncStatus = "local" | "pending" | "synced" | "failed" | "conflict";

/** What every synced table stores in the clear; all other fields are Sealed. */
export interface StoredRow {
  id: string;
  version: number; // last version this device saw from the server; 0 = never synced
  updated_at: string;
  deleted_at: string | null;
  _sync: { status: SyncStatus };
  [field: string]: unknown;
}

export type OpStatus = "pending" | "sent" | "acked" | "failed" | "conflict";

export interface OutboxRow {
  op_id: string; // UUID v7, so primary-key order is creation order
  table: string; // server table name
  row_id: string;
  op: "upsert" | "delete";
  base_version: number;
  payload: Sealed | null;
  status: OpStatus;
  attempts: number;
  last_error: string | null;
  created_at: string;
}

export interface ConflictRow {
  op_id: string;
  table: string;
  row_id: string;
  local: Sealed;
  server: Sealed;
  created_at: string;
}

export interface SyncStateRow {
  key: "cursor" | "lastSyncedAt" | "clockSkewMs";
  value: number;
}

export interface LeaseRow {
  key: string;
  owner: string;
  expires: number;
}

/**
 * Migration policy: never edit a version that has been released — add `version(n + 1)` with only
 * the tables that change, plus an `.upgrade()` when existing rows need converting.
 */
export class ArogyaxDb extends Dexie {
  kv!: EntityTable<KvRow, "key">;
  session!: EntityTable<SessionRow, "id">;
  profile!: EntityTable<StoredRow, "id">;
  outbox!: EntityTable<OutboxRow, "op_id">;
  sync_state!: EntityTable<SyncStateRow, "key">;
  conflicts!: EntityTable<ConflictRow, "op_id">;
  personal_notes!: EntityTable<StoredRow, "id">;
  leases!: EntityTable<LeaseRow, "key">;

  constructor(name = "arogyax") {
    super(name);
    this.version(1).stores({ kv: "key", session: "id", profile: "id" });
    this.version(2).stores({
      outbox: "op_id, status, table, [table+row_id]",
      sync_state: "key",
      conflicts: "op_id, [table+row_id]",
      personal_notes: "id, updated_at",
      leases: "key",
    });
  }
}

export const db = new ArogyaxDb();
