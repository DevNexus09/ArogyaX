import { useLiveQuery } from "dexie-react-hooks";

import type { SyncChipKind } from "../components/ui";
import { db, type SyncStatus } from "../db";
import { useStore } from "../lib/store";
import { syncingStore } from "./engine";
import { readConflicts, readRow, readRows } from "./repository";
import type { Row, SyncTable } from "./tables";

export interface SyncStatusInfo {
  pendingCount: number;
  failedCount: number;
  conflictCount: number;
  lastSyncedAt: number | null;
  syncing: boolean;
}

const NOTHING = { pendingCount: 0, failedCount: 0, conflictCount: 0, lastSyncedAt: null };

export function useSyncStatus(): SyncStatusInfo {
  const syncing = useStore(syncingStore);
  const counts = useLiveQuery(async () => {
    const [pendingCount, failedCount, conflictCount, last] = await Promise.all([
      db.outbox.where("status").anyOf("pending", "sent").count(),
      db.outbox.where("status").equals("failed").count(),
      db.conflicts.count(),
      db.sync_state.get("lastSyncedAt"),
    ]);
    return { pendingCount, failedCount, conflictCount, lastSyncedAt: last?.value ?? null };
  });
  return { ...(counts ?? NOTHING), syncing };
}

/** undefined while loading. */
export const useRows = <T extends SyncTable>(table: T): Row<T>[] | undefined =>
  useLiveQuery(() => readRows(table), [table]);

/** undefined while loading, null when there is no such row. */
export const useRow = <T extends SyncTable>(table: T, id: string): Row<T> | null | undefined =>
  useLiveQuery(async () => (await readRow(table, id)) ?? null, [table, id]);

export const useConflicts = () => useLiveQuery(readConflicts);

/** The user's one profile row: undefined while loading, null when not filled in yet. */
export function useProfile(): Row<"patient_profiles"> | null | undefined {
  const rows = useRows("patient_profiles");
  return rows && (rows[0] ?? null);
}

/** A conflict is shown as "failed" on chips: it needs the user, like an error does. */
export const chipKind = (status: SyncStatus): SyncChipKind =>
  status === "conflict" ? "failed" : status;
