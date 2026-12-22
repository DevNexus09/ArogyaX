import { describe, expect, it } from "vitest";

import { restoreSession } from "../auth/session";
import { db } from "../db";
import { localWrite, readRow, readRows } from "../sync/repository";
import { readRaw, setupFakeApi } from "../test/session";
import {
  assertKeyCurrent,
  hasPinStore,
  isSealed,
  keyStateStore,
  KeyChangedError,
  LockedError,
  lockKey,
  openValue,
  pinWaitMs,
  sealValue,
  setPin,
  unlockWithPin,
  verifyPin,
} from "./crypto";

setupFakeApi();
const NOTE = { title: "গোপন", body: "chest hurts at night", tags: ["visit"] };
const PIN = "482913";

describe("sealing", () => {
  it("round-trips any JSON value, with a fresh IV each time", async () => {
    for (const value of ["বাংলা 🙂", 12.5, null, ["a"], { a: 1 }]) {
      const sealed = await sealValue("t", "f", value);
      expect(isSealed(sealed)).toBe(true);
      expect(await openValue("t", "f", sealed)).toEqual(value);
    }
    expect((await sealValue("t", "f", "x")).iv).not.toBe((await sealValue("t", "f", "x")).iv);
  });

  it("refuses a ciphertext moved to another field", async () => {
    const sealed = await sealValue("personal_notes", "title", "x");
    await expect(openValue("personal_notes", "body", sealed)).rejects.toThrow();
  });
});

describe("what is stored", () => {
  it("holds ciphertext only: rows, outbox and session token", async () => {
    await localWrite("personal_notes", NOTE);
    await localWrite("patient_profiles", { full_name: "Rahima Begum", phone: "+8801712345678" });
    const [note] = await readRaw("personal_notes");
    expect(note).toMatchObject({
      title: { iv: expect.any(String), ct: expect.any(String) },
      body: { iv: expect.any(String), ct: expect.any(String) },
      tags: { iv: expect.any(String), ct: expect.any(String) },
    });
    const everything = JSON.stringify(
      await Promise.all(["personal_notes", "profile", "outbox", "session"].map(readRaw)),
    );
    for (const secret of ["গোপন", "chest", "Rahima Begum", "01712345678", "refresh-"]) {
      expect(everything).not.toContain(secret);
    }
  });

  it("stores a key that cannot be exported", async () => {
    const [record] = await readRaw("kv");
    const { key } = record?.value as { key: CryptoKey };
    expect(key.extractable).toBe(false);
  });

  it("refuses plaintext in an encrypted field, on insert and on update", async () => {
    const row = { id: "x", version: 0, updated_at: "", deleted_at: null };
    const sync = { _sync: { status: "local" as const } };
    await expect(db.personal_notes.add({ ...row, ...sync, body: "plain" })).rejects.toThrow(
      /unencrypted/,
    );
    const id = await localWrite("personal_notes", NOTE);
    await expect(db.personal_notes.update(id, { body: "plain" })).rejects.toThrow(/unencrypted/);
  });
});

describe("PIN", () => {
  it("keeps the data readable and needs the PIN after a restart", async () => {
    const id = await localWrite("personal_notes", NOTE);
    await setPin(PIN);
    expect(await readRow("personal_notes", id)).toMatchObject(NOTE);

    await restoreSession(); // app start: nothing in memory
    expect(keyStateStore.get()).toBe("locked");
    await expect(readRows("personal_notes")).rejects.toThrow(LockedError);
    expect(await unlockWithPin("000000")).toBe(false);
    expect(keyStateStore.get()).toBe("locked");
    expect(await unlockWithPin(PIN)).toBe(true);
    expect(await readRow("personal_notes", id)).toMatchObject(NOTE);
  });

  it("stores no usable key while a PIN is set", async () => {
    await setPin(PIN);
    const record = (await readRaw("kv")).find((r) => r.key === "dataKey");
    expect(record?.value).toMatchObject({ mode: "pin", iterations: 310_000 });
    expect(record?.value).not.toHaveProperty("key");
  });

  it("can be changed and removed without losing data", async () => {
    const id = await localWrite("personal_notes", NOTE);
    await setPin(PIN);
    await setPin("775533");
    lockKey();
    expect(await unlockWithPin(PIN)).toBe(false);
    expect(await unlockWithPin("775533")).toBe(true);
    await setPin(null);
    expect(hasPinStore.get()).toBe(false);
    await restoreSession();
    expect(keyStateStore.get()).toBe("ready");
    expect(await readRow("personal_notes", id)).toMatchObject(NOTE);
  });

  it("makes you wait after five wrong tries, even with the right PIN", async () => {
    await setPin(PIN);
    for (let i = 0; i < 5; i++) expect(await verifyPin("111111")).toBe(false);
    expect(await pinWaitMs()).toBeGreaterThan(0);
    expect(await verifyPin(PIN)).toBe(false);
  });

  it("detects that another tab replaced the key", async () => {
    await assertKeyCurrent();
    const record = await db.kv.get("dataKey");
    await db.kv.put({ key: "dataKey", value: { ...(record?.value as object), keyId: "other" } });
    await expect(assertKeyCurrent()).rejects.toThrow(KeyChangedError);
    await expect(localWrite("personal_notes", NOTE)).rejects.toThrow(KeyChangedError);
    expect(await db.personal_notes.count()).toBe(0);
  });
});
