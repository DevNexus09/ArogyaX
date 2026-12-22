import { afterAll, afterEach, beforeAll, beforeEach } from "vitest";

import { authStore, login, wipeLocalData } from "../auth/session";
import { db } from "../db";
import { onlineStore } from "../lib/network";
import { idleLockStore } from "../security/idle";
import { FakeApi, PASSWORD, server } from "./server";

/** Starts every test with an empty device, a fresh fake API and (by default) a logged-in user. */
export function setupFakeApi({ loggedIn = true } = {}): { api: FakeApi } {
  const ctx = {} as { api: FakeApi };
  beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
  afterAll(() => server.close());
  beforeEach(async () => {
    ctx.api = new FakeApi();
    server.use(...ctx.api.handlers);
    localStorage.clear();
    await wipeLocalData();
    authStore.set({ status: "signedOut", lastUser: null });
    idleLockStore.set(false);
    onlineStore.set(true);
    if (loggedIn) await login("rahima@example.com", PASSWORD);
  });
  afterEach(() => server.resetHandlers());
  return ctx;
}

/** What is really on disk: read without Dexie and so without any of our code. */
export function readRaw(table: string): Promise<Record<string, unknown>[]> {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open(db.name);
    open.onerror = () => reject(new Error("open failed"));
    open.onsuccess = () => {
      const all = open.result.transaction(table).objectStore(table).getAll();
      all.onsuccess = () => {
        open.result.close();
        resolve(all.result as Record<string, unknown>[]);
      };
    };
  });
}
