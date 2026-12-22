/**
 * Encryption at rest for sensitive IndexedDB fields (design §7, docs/security/offline-auth.md).
 *
 * One AES-GCM-256 data key per login. Without a PIN it is kept in IndexedDB as a non-extractable
 * CryptoKey; with a PIN only a copy wrapped by a PBKDF2-derived key is stored, so the data cannot
 * be read until the PIN is typed.
 *
 * Dexie hooks are synchronous and WebCrypto is not, so hooks cannot do the encrypting. Rows are
 * sealed before a write transaction and opened after a read; the hooks installed by
 * registerEncryptedFields() are the safety net that refuses to store plaintext.
 */
import Dexie from "dexie";

import { db, type Sealed } from "../db";
import { createStore } from "../lib/store";

export const PBKDF2_ITERATIONS = 310_000;
export const PIN_MIN_LENGTH = 6;
const FREE_ATTEMPTS = 5;
const DATA_KEY = "dataKey";
const PIN_ATTEMPTS = "pinAttempts";

type KeyRecord =
  | { mode: "device"; keyId: string; key: CryptoKey }
  | { mode: "pin"; keyId: string; salt: string; iv: string; wrapped: string; iterations: number };

/** none: nobody logged in here · locked: needs the PIN · ready: rows can be read and written */
export type KeyState = "loading" | "none" | "locked" | "ready";
export const keyStateStore = createStore<KeyState>("loading");
export const hasPinStore = createStore<boolean>(false);

let current: { keyId: string; key: CryptoKey } | null = null;

export class LockedError extends Error {
  constructor() {
    super("local data is locked");
    this.name = "LockedError";
  }
}

export class KeyChangedError extends Error {
  constructor() {
    super("the data key was changed in another tab");
    this.name = "KeyChangedError";
  }
}

// --- bytes --------------------------------------------------------------------------------------

const encoder = new TextEncoder();
const decoder = new TextDecoder();

function toBase64(buffer: ArrayBuffer | Uint8Array): string {
  const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}

function fromBase64(text: string): Uint8Array<ArrayBuffer> {
  return Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
}

const randomBytes = (n: number) => crypto.getRandomValues(new Uint8Array(n));

// --- sealing values -----------------------------------------------------------------------------

export function isSealed(value: unknown): value is Sealed {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  return typeof v.iv === "string" && typeof v.ct === "string" && Object.keys(v).length === 2;
}

function requireKey(): CryptoKey {
  if (!current) throw new LockedError();
  return current.key;
}

// The place a value belongs to is authenticated, so a ciphertext cannot be moved to another field.
const context = (table: string, field: string) => encoder.encode(`${table}.${field}`);

async function sealWith(key: CryptoKey, value: unknown, aad: BufferSource): Promise<Sealed> {
  const iv = randomBytes(12);
  const data = encoder.encode(JSON.stringify(value ?? null));
  const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: aad }, key, data);
  return { iv: toBase64(iv), ct: toBase64(ct) };
}

async function openWith(key: CryptoKey, sealed: Sealed, aad: BufferSource): Promise<unknown> {
  const plain = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: fromBase64(sealed.iv), additionalData: aad },
    key,
    fromBase64(sealed.ct),
  );
  return JSON.parse(decoder.decode(plain));
}

export function sealValue(table: string, field: string, value: unknown): Promise<Sealed> {
  return sealWith(requireKey(), value, context(table, field));
}

export function openValue<T>(table: string, field: string, sealed: Sealed): Promise<T> {
  return openWith(requireKey(), sealed, context(table, field)) as Promise<T>;
}

// --- encrypted tables ---------------------------------------------------------------------------

const encryptedFields = new Map<string, readonly string[]>();

function assertSealed(table: string, values: object) {
  const row = values as Record<string, unknown>;
  for (const field of encryptedFields.get(table) ?? []) {
    const value = row[field];
    // null = "no value" (e.g. a delete has no payload); it reveals nothing.
    if (value !== undefined && value !== null && !isSealed(value)) {
      throw new Error(`refusing to store ${table}.${field} unencrypted`);
    }
  }
}

/** Opt a Dexie table in: these fields are sealed by sealRow() and may never be stored as text. */
export function registerEncryptedFields(table: string, fields: readonly string[]): void {
  const isNew = !encryptedFields.has(table);
  encryptedFields.set(table, fields);
  if (!isNew) return;
  db.table(table).hook("creating", (_key, row: object) => assertSealed(table, row));
  db.table(table).hook("updating", (changes: object) => assertSealed(table, changes));
}

export async function sealRow<T extends object>(table: string, row: T): Promise<T> {
  const out = { ...row } as Record<string, unknown>;
  await Promise.all(
    (encryptedFields.get(table) ?? []).map(async (field) => {
      if (field in out) out[field] = await sealValue(table, field, out[field]);
    }),
  );
  return out as T;
}

export async function openRow<T extends object>(table: string, row: object): Promise<T> {
  const out = { ...row } as Record<string, unknown>;
  await Promise.all(
    (encryptedFields.get(table) ?? []).map(async (field) => {
      const value = out[field];
      if (isSealed(value)) out[field] = await openValue(table, field, value);
    }),
  );
  return out as T;
}

/**
 * Call inside every transaction (include db.kv in it) that stores sealed rows. If another tab
 * changed the key after they were sealed, storing them would make them unreadable for good.
 */
export async function assertKeyCurrent(): Promise<void> {
  const record = await readRecord();
  if (!current || record?.keyId !== current.keyId) throw new KeyChangedError();
}

registerEncryptedFields("session", ["refreshToken"]);
registerEncryptedFields("outbox", ["payload"]);
registerEncryptedFields("conflicts", ["local", "server"]);
registerEncryptedFields("profile", [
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
]);
registerEncryptedFields("personal_notes", ["title", "body", "tags"]);

// --- data key lifecycle -------------------------------------------------------------------------

async function readRecord(): Promise<KeyRecord | undefined> {
  return (await db.kv.get(DATA_KEY))?.value as KeyRecord | undefined;
}

function activate(key: { keyId: string; key: CryptoKey } | null, state: KeyState) {
  current = key;
  keyStateStore.set(state);
}

const AES = { name: "AES-GCM", length: 256 } as const;

const generateKey = (extractable: boolean) =>
  crypto.subtle.generateKey(AES, extractable, ["encrypt", "decrypt"]);

/** Reads what is stored on this device. Call once at app start. */
export async function loadKey(): Promise<KeyState> {
  const record = await readRecord();
  hasPinStore.set(record?.mode === "pin");
  if (!record) activate(null, "none");
  else if (record.mode === "device") activate(record, "ready");
  else activate(null, "locked");
  return keyStateStore.get();
}

/** First login on this device: make a data key. Later logins keep the existing one. */
export async function ensureDataKey(): Promise<void> {
  if (current) return;
  if (await readRecord()) {
    await loadKey();
    if (!current) throw new LockedError();
    return;
  }
  const record: KeyRecord = {
    mode: "device",
    keyId: crypto.randomUUID(),
    key: await generateKey(false),
  };
  await db.kv.put({ key: DATA_KEY, value: record });
  hasPinStore.set(false);
  activate(record, "ready");
}

/** Forget the key in memory. Only useful with a PIN: otherwise it can simply be read again. */
export function lockKey(): void {
  if (hasPinStore.get() && keyStateStore.get() === "ready") activate(null, "locked");
}

/** The key is gone together with the wiped database (logout). */
export function forgetKey(): void {
  hasPinStore.set(false);
  activate(null, "none");
}

async function deriveWrapKey(pin: string, salt: Uint8Array<ArrayBuffer>, iterations: number) {
  const base = await crypto.subtle.importKey("raw", encoder.encode(pin), "PBKDF2", false, [
    "deriveKey",
  ]);
  return crypto.subtle.deriveKey(
    { name: "PBKDF2", hash: "SHA-256", salt, iterations },
    base,
    AES,
    false,
    ["wrapKey", "unwrapKey"],
  );
}

// --- PIN ----------------------------------------------------------------------------------------

interface Attempts {
  count: number;
  until: number;
}

/** Milliseconds until another PIN may be tried (0 = now). */
export async function pinWaitMs(now = Date.now()): Promise<number> {
  const attempts = (await db.kv.get(PIN_ATTEMPTS))?.value as Attempts | undefined;
  return Math.max(0, (attempts?.until ?? 0) - now);
}

async function recordWrongPin() {
  await db.transaction("rw", db.kv, async () => {
    const before = (await db.kv.get(PIN_ATTEMPTS))?.value as Attempts | undefined;
    const count = (before?.count ?? 0) + 1;
    // 5 free tries, then 30 s, 60 s, 120 s … up to an hour. Slows down a person holding the phone;
    // someone who copied the database is only slowed by PBKDF2 (see offline-auth.md).
    const over = count - FREE_ATTEMPTS;
    const wait = over < 0 ? 0 : Math.min(30_000 * 2 ** over, 3_600_000);
    await db.kv.put({ key: PIN_ATTEMPTS, value: { count, until: Date.now() + wait } });
  });
}

async function unwrap(record: KeyRecord & { mode: "pin" }, pin: string): Promise<CryptoKey | null> {
  const wrapKey = await deriveWrapKey(pin, fromBase64(record.salt), record.iterations);
  try {
    return await crypto.subtle.unwrapKey(
      "raw",
      fromBase64(record.wrapped),
      wrapKey,
      { name: "AES-GCM", iv: fromBase64(record.iv) },
      AES,
      false,
      ["encrypt", "decrypt"],
    );
  } catch {
    return null; // authentication failed: wrong PIN
  }
}

/** False for a wrong PIN, or while waiting after too many wrong ones. */
export async function unlockWithPin(pin: string): Promise<boolean> {
  const record = await readRecord();
  if (record?.mode !== "pin" || (await pinWaitMs()) > 0) return false;
  const key = await unwrap(record, pin);
  if (!key) {
    await recordWrongPin();
    return false;
  }
  await db.kv.delete(PIN_ATTEMPTS);
  activate({ keyId: record.keyId, key }, "ready");
  return true;
}

/** Sets, changes (pin) or removes (null) the PIN. Needs unlocked data. */
export async function setPin(pin: string | null): Promise<void> {
  const oldKey = requireKey();
  // The stored key cannot be exported, so a new one is made and every sealed value re-encrypted.
  const newKey = await generateKey(true);
  const keyId = crypto.randomUUID();
  let record: KeyRecord;
  if (pin === null) {
    const raw = await crypto.subtle.exportKey("raw", newKey);
    const key = await crypto.subtle.importKey("raw", raw, AES, false, ["encrypt", "decrypt"]);
    record = { mode: "device", keyId, key };
  } else {
    const salt = randomBytes(16);
    const iv = randomBytes(12);
    const wrapKey = await deriveWrapKey(pin, salt, PBKDF2_ITERATIONS);
    const wrapped = await crypto.subtle.wrapKey("raw", newKey, wrapKey, { name: "AES-GCM", iv });
    record = {
      mode: "pin",
      keyId,
      salt: toBase64(salt),
      iv: toBase64(iv),
      wrapped: toBase64(wrapped),
      iterations: PBKDF2_ITERATIONS,
    };
  }

  const tables = [...encryptedFields.keys()].map((name) => db.table(name));
  // One transaction: a crash leaves either everything under the old key or everything under the
  // new one. Dexie.waitFor keeps it open while WebCrypto works.
  await db.transaction("rw", [...tables, db.kv], async () => {
    await assertKeyCurrent();
    for (const table of tables) {
      const rows = (await table.toArray()) as Record<string, unknown>[];
      const resealed = await Dexie.waitFor(
        Promise.all(
          rows.map(async (row) => {
            const next = { ...row };
            for (const field of encryptedFields.get(table.name) ?? []) {
              const value = row[field];
              if (!isSealed(value)) continue;
              const aad = context(table.name, field);
              next[field] = await sealWith(newKey, await openWith(oldKey, value, aad), aad);
            }
            return next;
          }),
        ),
        60_000,
      );
      if (resealed.length) await table.bulkPut(resealed);
    }
    await db.kv.put({ key: DATA_KEY, value: record });
    await db.kv.delete(PIN_ATTEMPTS);
  });
  hasPinStore.set(pin !== null);
  activate({ keyId, key: record.mode === "device" ? record.key : newKey }, "ready");
}

/** Checks the PIN without changing the lock state (before changing or removing it). */
export async function verifyPin(pin: string): Promise<boolean> {
  const record = await readRecord();
  if (record?.mode !== "pin" || (await pinWaitMs()) > 0) return false;
  if (await unwrap(record, pin)) return true;
  await recordWrongPin();
  return false;
}
