import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { db } from "../db";
import { withLock } from "../lib/locks";
import { onlineStore } from "../lib/network";
import { sealRow } from "../security/crypto";
import { http, HttpResponse, server, url } from "../test/server";
import { setupFakeApi } from "../test/session";
import { backoffMs, clockSkewMs, SyncEngine } from "./engine";
import { debugExport } from "./diagnostics";
import {
  localDelete,
  localWrite,
  readConflicts,
  readRow,
  readRows,
  resolveConflict,
  retryFailed,
  type Conflict,
} from "./repository";

const ctx = setupFakeApi();
const NOTE = { title: "Ask", body: "since when?", tags: ["visit"] };
let engine: SyncEngine;
beforeEach(() => {
  engine = new SyncEngine();
});
afterEach(() => {
  engine.stop();
  vi.useRealTimers();
});

const note = (id: string) => readRow("personal_notes", id);
const ops = () => db.outbox.orderBy("op_id").toArray();
const loseAnswerOnce = () =>
  server.use(
    http.post(
      url("/sync/push"),
      async ({ request }) => {
        // The server applies the ops; the answer never arrives.
        const handler = ctx.api.handlers.find((h) => String(h.info.header).includes("/sync/push"));
        await handler?.run({ request, requestId: "x" });
        return HttpResponse.error();
      },
      { once: true },
    ),
  );

async function synced(fields = NOTE) {
  const id = await localWrite("personal_notes", fields);
  expect(await engine.syncNow()).toBe(true);
  return id;
}

/** This device and another one edit the same note. */
async function makeConflict() {
  const id = await synced();
  ctx.api.put("personal_notes", id, { ...NOTE, body: "phone" });
  await localWrite("personal_notes", { id, ...NOTE, body: "laptop" });
  await engine.syncNow();
  const [conflict] = await readConflicts();
  return { id, conflict: conflict as Conflict };
}

describe("push", () => {
  it("writes offline, then syncs", async () => {
    onlineStore.set(false);
    const id = await localWrite("personal_notes", NOTE);
    expect(await engine.syncNow()).toBe(false);
    expect(await note(id)).toMatchObject({ version: 0, _sync: { status: "pending" } });
    expect(ctx.api.pushed).toHaveLength(0);

    onlineStore.set(true);
    expect(await engine.syncNow()).toBe(true);
    expect(await note(id)).toMatchObject({ ...NOTE, version: 1, _sync: { status: "synced" } });
    expect(await db.outbox.count()).toBe(0);
    expect(ctx.api.rows.get(id)?.row).toMatchObject(NOTE);
  });

  it("folds several offline edits into one op", async () => {
    const id = await localWrite("personal_notes", NOTE);
    await localWrite("personal_notes", { id, body: "two" });
    await localWrite("personal_notes", { id, body: "three" });
    await engine.syncNow();
    expect(ctx.api.pushed.flat()).toHaveLength(1);
    expect(ctx.api.rows.get(id)?.row).toMatchObject({ body: "three", version: 1 });
  });

  it("never mentions a note that was created and deleted offline", async () => {
    const id = await localWrite("personal_notes", NOTE);
    await localDelete("personal_notes", id);
    await engine.syncNow();
    expect(ctx.api.pushed).toHaveLength(0);
    expect(await note(id)).toBeUndefined();
  });

  it("deletes on the server and then forgets the row", async () => {
    const id = await synced();
    await localDelete("personal_notes", id);
    expect(await readRows("personal_notes")).toEqual([]);
    await engine.syncNow();
    expect(ctx.api.rows.get(id)?.row.deleted_at).not.toBeNull();
    expect(await note(id)).toBeUndefined();
  });

  it("handles 'duplicate' after a lost answer: nothing twice, nothing lost", async () => {
    const id = await localWrite("personal_notes", NOTE);
    loseAnswerOnce();
    expect(await engine.syncNow()).toBe(false);
    expect((await ops())[0]).toMatchObject({
      status: "pending",
      attempts: 1,
      last_error: "network",
    });
    // Edited again before the resend: must become a second op on top of the first.
    await localWrite("personal_notes", { id, body: "later edit" });
    expect(await ops()).toHaveLength(2);
    expect(await engine.syncNow()).toBe(true);
    expect(ctx.api.rows.size).toBe(1);
    expect(ctx.api.rows.get(id)?.row).toMatchObject({ body: "later edit", version: 2 });
    expect(await note(id)).toMatchObject({ body: "later edit", _sync: { status: "synced" } });
  });

  it("does not hide another device's edit behind a duplicate", async () => {
    const id = await localWrite("personal_notes", NOTE);
    loseAnswerOnce();
    await engine.syncNow();
    ctx.api.put("personal_notes", id, { body: "other device" });
    await localWrite("personal_notes", { id, body: "mine" });
    await engine.syncNow();
    expect(await readConflicts()).toHaveLength(1);
    expect(ctx.api.rows.get(id)?.row.body).toBe("other device");
  });

  it("resends ops left as 'sent' by a killed tab", async () => {
    const id = await localWrite("personal_notes", NOTE);
    await db.outbox.toCollection().modify((op) => {
      op.status = "sent";
      op.attempts = 1;
    });
    await engine.syncNow();
    expect(await note(id)).toMatchObject({ version: 1, _sync: { status: "synced" } });
  });

  it("marks a rejected op failed, and a corrected edit replaces it", async () => {
    ctx.api.reject = (op) => (op.payload?.title === "bad" ? "invalid:title" : null);
    const id = await localWrite("personal_notes", { ...NOTE, title: "bad" });
    expect(await engine.syncNow()).toBe(true);
    expect((await ops())[0]).toMatchObject({ status: "failed", last_error: "invalid:title" });
    expect(await note(id)).toMatchObject({ _sync: { status: "failed" } });
    await engine.syncNow();
    expect(ctx.api.pushed).toHaveLength(1); // not retried by itself

    await retryFailed();
    await engine.syncNow();
    expect(ctx.api.pushed).toHaveLength(2);
    await localWrite("personal_notes", { id, title: "good" });
    await engine.syncNow();
    expect(await note(id)).toMatchObject({ title: "good", _sync: { status: "synced" } });
    expect(await db.outbox.count()).toBe(0);
  });

  it("splits by count and by size", async () => {
    for (let i = 0; i < 101; i++) await localWrite("personal_notes", { ...NOTE, body: `${i}` });
    await engine.syncNow();
    expect(ctx.api.pushed.map((b) => b.length)).toEqual([100, 1]);

    ctx.api.pushed = [];
    const big = "আ".repeat(20_000); // 60 kB in UTF-8
    for (let i = 0; i < 15; i++) await localWrite("personal_notes", { ...NOTE, body: big });
    await engine.syncNow();
    expect(ctx.api.pushed.length).toBe(2);
    for (const batch of ctx.api.pushed) {
      expect(new TextEncoder().encode(JSON.stringify({ ops: batch })).length).toBeLessThan(
        1_000_000,
      );
    }
  });

  it("two tabs do not push the same op twice", async () => {
    await localWrite("personal_notes", NOTE);
    const other = new SyncEngine();
    expect(await Promise.all([engine.syncNow(), other.syncNow()])).toEqual([true, true]);
    expect(ctx.api.pushed.flat()).toHaveLength(1);
  });
});

describe("pull", () => {
  it("pages through everything and removes deleted rows", async () => {
    const id = await synced();
    for (let i = 0; i < 501; i++) {
      ctx.api.log.push({ seq: ctx.api.log.length + 1, table: "personal_notes", id });
    }
    ctx.api.put("personal_notes", "0190aaaa-0000-7000-8000-00000000000b", NOTE);
    await engine.syncNow();
    expect(await readRows("personal_notes")).toHaveLength(2);
    expect((await db.sync_state.get("cursor"))?.value).toBe(ctx.api.log.length);

    ctx.api.put("personal_notes", id, {}, true);
    await engine.syncNow();
    expect(await note(id)).toBeUndefined();
  });

  it("ignores tables this version does not know", async () => {
    ctx.api.put("prescriptions", "0190aaaa-0000-7000-8000-00000000000c", {});
    expect(await engine.syncNow()).toBe(true);
  });
});

describe("conflicts", () => {
  it("keeps both versions until the user decides", async () => {
    const { id, conflict } = await makeConflict();
    expect(conflict).toMatchObject({ local: { body: "laptop" }, server: { body: "phone" } });
    expect(await note(id)).toMatchObject({ body: "laptop", _sync: { status: "conflict" } });

    // Further edits and server changes update the two sides instead of piling up.
    await localWrite("personal_notes", { id, body: "laptop 2" });
    ctx.api.put("personal_notes", id, { body: "phone 2" });
    await engine.syncNow();
    const all = await readConflicts();
    expect(all).toHaveLength(1);
    expect(all[0]).toMatchObject({
      local: { body: "laptop 2" },
      server: { body: "phone 2", version: 3 },
    });
  });

  it("keep mine: overwrites the server copy", async () => {
    const { id, conflict } = await makeConflict();
    await resolveConflict(conflict, { kind: "mine" });
    await engine.syncNow();
    expect(ctx.api.rows.get(id)?.row).toMatchObject({ body: "laptop", version: 3 });
    expect(await note(id)).toMatchObject({ body: "laptop", _sync: { status: "synced" } });
    expect(await db.conflicts.count()).toBe(0);
  });

  it("use server: drops the local edit", async () => {
    const { id, conflict } = await makeConflict();
    await resolveConflict(conflict, { kind: "server" });
    expect(await note(id)).toMatchObject({
      body: "phone",
      version: 2,
      _sync: { status: "synced" },
    });
    expect(await db.outbox.count()).toBe(0);
  });

  it("merge: saves the combined text", async () => {
    const { id, conflict } = await makeConflict();
    await resolveConflict(conflict, { kind: "merge", fields: { body: "both" } });
    await engine.syncNow();
    expect(ctx.api.rows.get(id)?.row).toMatchObject({ body: "both", title: NOTE.title });
  });

  it("edit against a delete, both ways", async () => {
    const id = await synced();
    ctx.api.put("personal_notes", id, {}, true);
    await localWrite("personal_notes", { id, body: "still needed" });
    await engine.syncNow();
    const [first] = await readConflicts();
    expect(first?.server.deleted_at).toBeTruthy();
    await resolveConflict(first as Conflict, { kind: "mine" });
    await engine.syncNow();
    expect(ctx.api.rows.get(id)?.row).toMatchObject({ body: "still needed", deleted_at: null });

    ctx.api.put("personal_notes", id, { body: "changed elsewhere" });
    await localDelete("personal_notes", id);
    await engine.syncNow();
    const [second] = await readConflicts();
    expect(second?.local.deleted_at).toBeTruthy();
    await resolveConflict(second as Conflict, { kind: "mine" });
    await engine.syncNow();
    expect(ctx.api.rows.get(id)?.row.deleted_at).not.toBeNull();
  });

  it("a form opened before a pull does not overwrite what the pull brought", async () => {
    const id = await synced();
    const seen = await note(id);
    ctx.api.put("personal_notes", id, { body: "other device" });
    await engine.syncNow();
    await localWrite("personal_notes", { id, ...NOTE, body: "typed meanwhile" }, { seen });
    await engine.syncNow();
    expect(ctx.api.rows.get(id)?.row.body).toBe("other device");
    expect(await readConflicts()).toHaveLength(1);
  });

  it("a form opened while our own save was in flight does not conflict", async () => {
    const id = await localWrite("personal_notes", NOTE);
    const seen = await note(id);
    await engine.syncNow();
    await localWrite("personal_notes", { id, ...NOTE, body: "second" }, { seen });
    await engine.syncNow();
    expect(await readConflicts()).toHaveLength(0);
    expect(ctx.api.rows.get(id)?.row.body).toBe("second");
  });

  it("a profile created on two devices ends up as one row, under the server's id", async () => {
    const serverId = "0190aaaa-0000-7000-8000-00000000000d";
    ctx.api.put("patient_profiles", serverId, { full_name: "Phone", known_conditions: [] });
    await localWrite("patient_profiles", { full_name: "Laptop" });
    await engine.syncNow();
    const [conflict] = await readConflicts();
    expect(conflict).toMatchObject({ server: { id: serverId } });
    await resolveConflict(conflict as Conflict, { kind: "mine" });
    await engine.syncNow();
    const rows = await readRows("patient_profiles");
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ id: serverId, full_name: "Laptop", version: 2 });
  });
});

describe("retry and timing", () => {
  it("backs off from about 2 s up to 5 min", () => {
    expect(backoffMs(1, () => 0.5)).toBe(2000);
    expect(backoffMs(2, () => 0.5)).toBe(4000);
    expect(backoffMs(1, () => 0)).toBe(1500);
    expect(backoffMs(30, () => 1)).toBe(300_000);
  });

  it("retries by itself after a failure", async () => {
    vi.spyOn(Math, "random").mockReturnValue(0);
    let calls = 0;
    server.use(
      http.get(
        url("/sync/pull"),
        () => {
          calls += 1;
          return HttpResponse.json({}, { status: 500 });
        },
        { once: true },
      ),
    );
    engine.start();
    await vi.waitFor(() => expect(calls).toBe(1));
    expect(await db.sync_state.get("lastSyncedAt")).toBeUndefined();
    await vi.waitFor(async () => expect(await db.sync_state.get("lastSyncedAt")).toBeDefined(), {
      timeout: 4000,
    });
    vi.restoreAllMocks();
  });

  it("syncs soon after an edit, and when the connection returns", async () => {
    engine.start();
    const id = await localWrite("personal_notes", NOTE);
    await vi.waitFor(async () => expect((await note(id))?._sync.status).toBe("synced"), 3000);
    onlineStore.set(false);
    const second = await localWrite("personal_notes", NOTE);
    onlineStore.set(true);
    await vi.waitFor(async () => expect((await note(second))?._sync.status).toBe("synced"), 3000);
  });

  it("computes clock skew from the middle of the request", () => {
    const at = Date.parse("2026-12-22T10:00:00Z");
    expect(clockSkewMs("2026-12-22T10:00:00Z", at - 100, at + 100)).toBe(0);
    expect(clockSkewMs("2026-12-22T09:50:00Z", at, at)).toBe(600_000);
  });

  it("the fallback lock lets one holder in at a time", async () => {
    const events: string[] = [];
    const job = (name: string) => () =>
      withLock("test", async () => {
        events.push(`${name} in`);
        await new Promise((r) => setTimeout(r, 30));
        events.push(`${name} out`);
      });
    await Promise.all([job("a")(), job("b")()]);
    expect(events).toEqual(["a in", "a out", "b in", "b out"]);
  });
});

it("the debug export holds no health text", async () => {
  await localWrite("personal_notes", NOTE);
  const text = JSON.stringify(await debugExport());
  expect(text).toContain("personal_notes");
  expect(text).not.toContain("payload");
  expect(text).not.toContain('"ct"');
});

it("keeps the old base version when a pull lands while a save is being encrypted", async () => {
  const id = await localWrite("personal_notes", NOTE);
  await engine.syncNow();
  const seen = await note(id);
  const theirs = await sealRow("personal_notes", { ...NOTE, body: "other device" });
  await Promise.all([
    localWrite("personal_notes", { id, ...NOTE, body: "mine" }, { seen }),
    db.personal_notes.update(id, { ...theirs, version: 2 }),
  ]);
  expect((await ops())[0]).toMatchObject({ base_version: 1 });
  expect(await note(id)).toMatchObject({ body: "mine" });
});
