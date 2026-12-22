/// <reference lib="webworker" />
import { ExpirationPlugin } from "workbox-expiration";
import {
  cleanupOutdatedCaches,
  createHandlerBoundToURL,
  precacheAndRoute,
} from "workbox-precaching";
import { NavigationRoute, registerRoute } from "workbox-routing";
import { CacheFirst, NetworkFirst } from "workbox-strategies";

declare const self: ServiceWorkerGlobalScope;

const SYNC_TAG = "arogyax-sync"; // same as src/sync/engine.ts

// App shell and fonts.
precacheAndRoute(self.__WB_MANIFEST);
cleanupOutdatedCaches();
registerRoute(
  new NavigationRoute(createHandlerBoundToURL("index.html"), { denylist: [/^\/api\//] }),
);

// The content/model manifest is the ONLY API response that may be cached: it is public. Everything
// else is personal and lives encrypted in IndexedDB, never in Cache Storage.
registerRoute(
  ({ url, request }) => request.method === "GET" && url.pathname === "/api/v1/manifest",
  new NetworkFirst({ cacheName: "manifest", networkTimeoutSeconds: 5 }),
);
registerRoute(
  ({ request, url }) => request.destination === "image" && !url.pathname.startsWith("/api/"),
  new CacheFirst({ cacheName: "images", plugins: [new ExpirationPlugin({ maxEntries: 100 })] }),
);

self.addEventListener("message", (event) => {
  if ((event.data as { type?: string } | null)?.type === "SKIP_WAITING") void self.skipWaiting();
});

interface SyncEvent extends ExtendableEvent {
  readonly tag: string;
}

/**
 * Background Sync: wake the open tabs. With no tab open we do nothing on purpose: syncing needs the
 * access token and the data key, which exist only in page memory. Doing it here would mean refreshing
 * tokens and decrypting health data in a worker the user cannot see, and with a PIN set it could not
 * work at all. The queue is safe in IndexedDB and goes out the next time the app is opened.
 */
self.addEventListener("sync" as keyof ServiceWorkerGlobalScopeEventMap, (raw) => {
  const event = raw as SyncEvent;
  if (event.tag !== SYNC_TAG) return;
  event.waitUntil(
    self.clients.matchAll({ type: "window" }).then((clients) => {
      for (const client of clients) client.postMessage({ type: SYNC_TAG });
    }),
  );
});
