import { configureAuth, publicApi, unwrap } from "../api/client";
import { db, type User } from "../db";
import { withLock } from "../lib/locks";
import { createStore } from "../lib/store";
import {
  assertKeyCurrent,
  ensureDataKey,
  forgetKey,
  keyStateStore,
  loadKey,
  openValue,
  sealValue,
} from "../security/crypto";

export type AuthState =
  | { status: "loading" }
  /** `lastUser` is set when the session expired: their data is still on this device. */
  | { status: "signedOut"; lastUser: User | null }
  | { status: "signedIn"; user: User };

export const authStore = createStore<AuthState>({ status: "loading" });

let accessToken: string | null = null; // memory only (design C7)
let refreshing: Promise<string | null> | null = null;

const channel =
  typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel("arogyax-auth");
/** Tells the other tabs that the login or the data key changed, so they start over. */
export function announceAuthChange(): void {
  channel?.postMessage("changed");
}
export function onAuthChangeElsewhere(listener: () => void): () => void {
  channel?.addEventListener("message", listener);
  return () => channel?.removeEventListener("message", listener);
}

export function getAccessToken(): string | null {
  return accessToken;
}

/** On lock: nothing may call the API until the user is back. */
export function dropAccessToken(): void {
  accessToken = null;
}

function deviceLabel(): string {
  const ua = navigator.userAgent;
  const os = /Android|iPhone|iPad|Windows|Mac OS|Linux/.exec(ua)?.[0] ?? "Device";
  const browser = /Edg|Firefox|Chrome|Safari/.exec(ua)?.[0]?.replace("Edg", "Edge") ?? "Browser";
  return `${browser} · ${os}`;
}

/** Reads the cached session. Works offline: a cached session opens the app without the network. */
export async function restoreSession(): Promise<void> {
  await loadKey();
  const row = await db.session.get("current");
  if (!row) authStore.set({ status: "signedOut", lastUser: null });
  else if (!row.refreshToken) authStore.set({ status: "signedOut", lastUser: row.user });
  else authStore.set({ status: "signedIn", user: row.user });
}

/** With `refreshId`, saves only if no newer login came in since that refresh began (else false). */
async function saveTokens(user: User, refreshToken: string, refreshId?: string): Promise<boolean> {
  const sealed = await sealValue("session", "refreshToken", refreshToken);
  return db.transaction("rw", db.session, db.kv, async () => {
    await assertKeyCurrent();
    if (refreshId && (await db.session.get("current"))?.refreshId !== refreshId) return false;
    await db.session.put({
      id: "current",
      user,
      refreshToken: sealed,
      deviceLabel: deviceLabel(),
      lastOnlineAt: new Date().toISOString(),
    });
    return true;
  });
}

/** Throws ApiFailure (bad credentials, not verified…) or a network error. */
export async function login(email: string, password: string): Promise<User> {
  const tokens = unwrap(
    await publicApi.POST("/api/v1/auth/login", {
      body: { email, password, device_label: deviceLabel() },
    }),
  );
  const previous = await db.session.get("current");
  // The same person logging in again keeps their unsynced work; anyone else starts clean.
  if (previous && previous.user.id !== tokens.user.id) await wipeLocalData();
  await ensureDataKey();
  await saveTokens(tokens.user, tokens.refresh_token);
  accessToken = tokens.access_token;
  authStore.set({ status: "signedIn", user: tokens.user });
  announceAuthChange();
  return tokens.user;
}

/** Password check after the idle lock when no PIN is set. The old login is ended on the server. */
export async function reauthenticate(password: string): Promise<void> {
  const row = await db.session.get("current");
  if (!row) throw new Error("no session");
  const old = row.refreshToken
    ? await openValue<string>("session", "refreshToken", row.refreshToken)
    : null;
  const tokens = unwrap(
    await publicApi.POST("/api/v1/auth/login", {
      body: { email: row.user.email, password, device_label: deviceLabel() },
    }),
  );
  await saveTokens(tokens.user, tokens.refresh_token);
  accessToken = tokens.access_token;
  authStore.set({ status: "signedIn", user: tokens.user });
  if (old) {
    await publicApi
      .POST("/api/v1/auth/logout", { body: { refresh_token: old } })
      .catch(() => undefined);
  }
}

/**
 * The server ended this session. Local data stays (it may hold unsynced work), tokens go.
 *
 * Logging in does not wait for a running refresh, so the bad news may be about an older login.
 * `refreshId` names the refresh that failed (a login clears it); without one, no token was stored.
 * If a newer login is there by now it is left alone, and its access token is returned.
 */
async function expireSession(refreshId?: string): Promise<string | null> {
  const ended = await db.transaction("rw", db.session, async () => {
    const row = await db.session.get("current");
    if (row?.refreshToken && (!refreshId || row.refreshId !== refreshId)) return null;
    await db.session.update("current", { refreshToken: null });
    return { lastUser: row?.user ?? null };
  });
  if (!ended) return accessToken;
  accessToken = null;
  authStore.set({ status: "signedOut", ...ended });
  return null;
}

async function doRefresh(): Promise<string | null> {
  // Tabs share one refresh token, and the server treats a reused one as stolen. The lock makes
  // tabs take turns, and the token is read inside it so each sees what the last one stored.
  return withLock("arogyax-refresh", async () => {
    // Stored before sending: if the answer gets lost, the server knows the repeat by this id and
    // does not take the already replaced token for a stolen one. One transaction, so that the id
    // cannot end up on a login that came in after the read.
    const newId = crypto.randomUUID();
    const row = await db.transaction("rw", db.session, async () => {
      const stored = await db.session.get("current");
      if (stored && !stored.refreshId) await db.session.update("current", { refreshId: newId });
      return stored;
    });
    if (!row?.refreshToken) return expireSession(); // another tab found out first
    const requestId = row.refreshId ?? newId;
    const token = await openValue<string>("session", "refreshToken", row.refreshToken);
    const result = await publicApi.POST("/api/v1/auth/refresh", {
      body: { refresh_token: token, request_id: requestId },
    });
    if (result.response.status === 401) return expireSession(requestId);
    const tokens = unwrap(result); // 429/5xx: throws, and the session is kept
    if (!(await saveTokens(tokens.user, tokens.refresh_token, requestId))) return accessToken;
    accessToken = tokens.access_token;
    authStore.set({ status: "signedIn", user: tokens.user });
    return accessToken;
  });
}

/** Single-flight: concurrent 401s share one refresh. Null when the session is over. */
export function refresh(): Promise<string | null> {
  refreshing ??= doRefresh().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

/** Entries that hold API responses. There should never be any (sw.ts caches only the manifest). */
export async function clearUserCaches(): Promise<string[]> {
  if (typeof caches === "undefined") return [];
  const found: string[] = [];
  for (const name of await caches.keys()) {
    const cache = await caches.open(name);
    for (const request of await cache.keys()) {
      const { pathname } = new URL(request.url);
      if (pathname.startsWith("/api/") && pathname !== "/api/v1/manifest") {
        found.push(pathname);
        await cache.delete(request);
      }
    }
  }
  return found;
}

/** Removes the data key and every user table from this device. */
export async function wipeLocalData(): Promise<void> {
  accessToken = null;
  await db.transaction("rw", db.tables, () => Promise.all(db.tables.map((t) => t.clear())));
  forgetKey();
  const leaked = await clearUserCaches();
  if (leaked.length) console.error("API responses found in Cache Storage and removed", leaked);
}

/** Explicit logout: ends the session on the server if reachable, and wipes this device. */
export async function logout(): Promise<void> {
  const row = await db.session.get("current");
  if (row?.refreshToken && keyStateStore.get() === "ready") {
    try {
      const token = await openValue<string>("session", "refreshToken", row.refreshToken);
      await publicApi.POST("/api/v1/auth/logout", {
        body: { refresh_token: token },
        signal: AbortSignal.timeout(5000),
      });
    } catch {
      // Offline: the token dies with the local data and expires on the server.
    }
  }
  await wipeLocalData();
  authStore.set({ status: "signedOut", lastUser: null });
  announceAuthChange();
}

configureAuth({ getAccessToken, refresh });
