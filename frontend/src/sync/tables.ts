import type { components } from "../api/schema";
import { db, type StoredRow } from "../db";

export type ProfileFields = Required<Omit<components["schemas"]["ProfileIn"], "id" | "version">>;

export interface NoteFields {
  title: string;
  body: string;
  tags: string[];
}

/** Server table name -> its editable fields. Later phases add a line here and below. */
export interface SyncFields {
  patient_profiles: ProfileFields;
  personal_notes: NoteFields;
}
export type SyncTable = keyof SyncFields;

/** A row as the app sees it: decrypted. */
export type Row<T extends SyncTable> = SyncFields[T] &
  Pick<StoredRow, "id" | "version" | "updated_at" | "deleted_at" | "_sync">;

interface TableConfig<T extends SyncTable> {
  /** Dexie table */
  local: "profile" | "personal_notes";
  /** What a push sends, and what the conflict page compares */
  fields: readonly (keyof SyncFields[T] & string)[];
  /** One row per user: two devices may create it under different ids */
  singleton: boolean;
}

export const SYNC_TABLES: { [T in SyncTable]: TableConfig<T> } = {
  patient_profiles: {
    local: "profile",
    fields: [
      "full_name",
      "date_of_birth",
      "sex",
      "height_cm",
      "weight_kg",
      "district",
      "phone",
      "emergency_contact_name",
      "emergency_contact_phone",
      "known_conditions",
      "allergies",
      "preferred_reply_script",
    ],
    singleton: true,
  },
  personal_notes: { local: "personal_notes", fields: ["title", "body", "tags"], singleton: false },
};

export function isSyncTable(name: string): name is SyncTable {
  return Object.hasOwn(SYNC_TABLES, name);
}

export const localTable = (table: SyncTable) => db[SYNC_TABLES[table].local];

export function pickFields<T extends SyncTable>(table: T, row: object): SyncFields[T] {
  const source = row as Record<string, unknown>;
  return Object.fromEntries(
    SYNC_TABLES[table].fields.map((f) => [f, source[f] ?? null]),
  ) as unknown as SyncFields[T];
}

export function sameFields(table: SyncTable, a: object, b: object): boolean {
  return JSON.stringify(pickFields(table, a)) === JSON.stringify(pickFields(table, b));
}
