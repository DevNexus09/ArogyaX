import { describe, expect, it, vi } from "vitest";

import { api, ApiFailure } from "../api/client";
import { db } from "../db";
import { keyStateStore } from "../security/crypto";
import { localWrite } from "../sync/repository";
import { http, HttpResponse, makeUser, PASSWORD, server, url } from "../test/server";
import { readRaw, setupFakeApi } from "../test/session";
import {
  authStore,
  clearUserCaches,
  dropAccessToken,
  getAccessToken,
  login,
  logout,
  reauthenticate,
  refresh,
  restoreSession,
} from "./session";

const ctx = setupFakeApi();
const NOTE = { title: "t", body: "b", tags: [] };
const pull = () => api.GET("/api/v1/sync/pull", { params: { query: { cursor: 0, limit: 1 } } });

describe("login", () => {
  it("keeps the access token in memory only", async () => {
    expect(authStore.get()).toMatchObject({ status: "signedIn" });
    const token = getAccessToken();
    expect(token).toMatch(/^access-/);
    const stored = JSON.stringify(await Promise.all(db.tables.map((t) => readRaw(t.name))));
    expect(stored).not.toContain(token);
  });

  it("reports wrong credentials and leaves the session alone", async () => {
    await expect(login("rahima@example.com", "wrong")).rejects.toThrow(ApiFailure);
    expect(authStore.get().status).toBe("signedIn");
  });

  it("wipes the previous person's data when someone else logs in", async () => {
    await localWrite("personal_notes", NOTE);
    ctx.api.users.push(makeUser({ id: "other", email: "karim@example.com" }));
    await login("karim@example.com", PASSWORD);
    expect(await db.personal_notes.count()).toBe(0);
    expect(await db.outbox.count()).toBe(0);
  });
});

describe("refresh", () => {
  it("repeats a refresh whose answer was lost under the same id, then uses a new one", async () => {
    const ids: unknown[] = [];
    let lose = true;
    server.use(
      http.post(url("/auth/refresh"), async ({ request }) => {
        ids.push(((await request.clone().json()) as { request_id?: string }).request_id);
        if (lose) return HttpResponse.error();
        return undefined; // on to the normal handler
      }),
    );
    await expect(refresh()).rejects.toThrow();
    lose = false;
    await refresh();
    await refresh();
    expect(ids[0]).toEqual(expect.any(String));
    expect(ids[1]).toBe(ids[0]);
    expect(ids[2]).not.toBe(ids[0]);
  });

  it("signs this tab out when another tab found the session ended", async () => {
    await db.session.update("current", { refreshToken: null });
    dropAccessToken();
    expect(await refresh()).toBeNull();
    expect(authStore.get()).toMatchObject({
      status: "signedOut",
      lastUser: { email: "rahima@example.com" },
    });
  });

  it("shares one refresh between concurrent 401s and repeats each request", async () => {
    ctx.api.validTokens.clear();
    const results = await Promise.all([pull(), pull(), pull()]);
    expect(results.map((r) => r.response.status)).toEqual([200, 200, 200]);
    expect(ctx.api.refreshCalls).toBe(1);
  });

  it("repeats a POST with its body", async () => {
    ctx.api.validTokens.clear();
    const result = await api.POST("/api/v1/sync/push", { body: { ops: [] } });
    expect(result.data).toEqual({ results: [] });
  });

  it("does not loop when the new token is refused as well", async () => {
    const seen = vi.fn();
    server.use(
      http.get(url("/sync/pull"), () => {
        seen();
        return HttpResponse.json({}, { status: 401 });
      }),
    );
    expect((await pull()).response.status).toBe(401);
    expect(seen).toHaveBeenCalledTimes(2);
  });

  it("ends the session when refused, but keeps unsynced work for the next login", async () => {
    await localWrite("personal_notes", NOTE);
    ctx.api.refreshToken = "revoked-on-server";
    expect(await refresh()).toBeNull();
    expect(authStore.get()).toMatchObject({
      status: "signedOut",
      lastUser: { email: "rahima@example.com" },
    });
    expect((await db.session.get("current"))?.refreshToken).toBeNull();
    await login("rahima@example.com", PASSWORD);
    expect(await db.personal_notes.count()).toBe(1);
    expect(await db.outbox.count()).toBe(1);
  });

  // A refresh can finish after the user has logged in again. It must not touch the newer login.
  describe("that finishes after a newer login", () => {
    it("does not end it when the old token is refused", async () => {
      server.use(
        http.post(url("/auth/refresh"), async () => {
          await reauthenticate(PASSWORD);
          return HttpResponse.json({}, { status: 401 });
        }),
      );
      const token = await refresh();
      expect(authStore.get().status).toBe("signedIn");
      expect((await db.session.get("current"))?.refreshToken).not.toBeNull();
      expect(token).toBe(getAccessToken());
      expect((await pull()).response.status).toBe(200);
    });

    it("does not end it when there was no session before", async () => {
      vi.spyOn(db.session, "get").mockResolvedValueOnce(undefined); // read just before the login
      await refresh();
      expect(authStore.get().status).toBe("signedIn");
      expect((await db.session.get("current"))?.refreshToken).not.toBeNull();
    });

    it("does not replace its tokens", async () => {
      let newer: unknown;
      server.use(
        http.post(url("/auth/refresh"), async () => {
          await reauthenticate(PASSWORD);
          newer = (await db.session.get("current"))?.refreshToken;
          return HttpResponse.json({
            access_token: "late-access",
            refresh_token: "late-refresh",
            token_type: "bearer",
            user: makeUser(),
          });
        }),
      );
      expect(await refresh()).toBe(getAccessToken());
      expect(getAccessToken()).not.toBe("late-access");
      expect((await db.session.get("current"))?.refreshToken).toEqual(newer);
    });
  });

  it("keeps the session when the server is down or unreachable", async () => {
    server.use(http.post(url("/auth/refresh"), () => HttpResponse.json({}, { status: 503 })));
    await expect(refresh()).rejects.toThrow(ApiFailure);
    server.use(http.post(url("/auth/refresh"), () => HttpResponse.error()));
    await expect(refresh()).rejects.toThrow();
    expect(authStore.get().status).toBe("signedIn");
    expect((await db.session.get("current"))?.refreshToken).not.toBeNull();
  });
});

describe("offline start", () => {
  it("opens with the cached user and no network", async () => {
    server.use(http.all("*", () => HttpResponse.error()));
    dropAccessToken();
    authStore.set({ status: "loading" });
    await restoreSession();
    expect(authStore.get()).toMatchObject({
      status: "signedIn",
      user: { email: "rahima@example.com" },
    });
    expect(keyStateStore.get()).toBe("ready");
  });
});

describe("logout", () => {
  it("wipes every table and the key, even offline", async () => {
    await localWrite("personal_notes", NOTE);
    server.use(http.post(url("/auth/logout"), () => HttpResponse.error()));
    await logout();
    for (const table of db.tables) expect(await table.count(), table.name).toBe(0);
    expect(keyStateStore.get()).toBe("none");
    expect(getAccessToken()).toBeNull();
    expect(authStore.get()).toEqual({ status: "signedOut", lastUser: null });
  });

  it("finds and removes API responses in Cache Storage, except the public manifest", async () => {
    const entries = ["/api/v1/me/profile", "/api/v1/manifest", "/logo.svg"].map(
      (path) => new Request(`http://localhost:3000${path}`),
    );
    const cache = {
      keys: () => Promise.resolve([...entries]),
      delete: (r: Request) => Promise.resolve(entries.splice(entries.indexOf(r), 1).length > 0),
    };
    vi.stubGlobal("caches", {
      keys: () => Promise.resolve(["runtime"]),
      open: () => Promise.resolve(cache),
    });
    try {
      expect(await clearUserCaches()).toEqual(["/api/v1/me/profile"]);
      expect(await clearUserCaches()).toEqual([]);
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe("reauthenticate", () => {
  it("replaces the tokens after the right password", async () => {
    const before = getAccessToken();
    await expect(reauthenticate("wrong")).rejects.toThrow(ApiFailure);
    await reauthenticate(PASSWORD);
    expect(getAccessToken()).not.toBe(before);
    expect((await pull()).response.status).toBe(200);
  });
});
