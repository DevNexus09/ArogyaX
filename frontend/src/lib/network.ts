import { env } from "./env";
import { createStore, useStore } from "./store";

const PROBE_EVERY_MS = 30_000;
const PROBE_TIMEOUT_MS = 8_000;

/** True when the API is believed reachable, not merely when a network interface is up. */
export const onlineStore = createStore<boolean>(navigator.onLine);

/**
 * Asks the API's health endpoint. A captive portal answers 200 to anything, so the body is
 * checked too: that is why this is a GET and not a HEAD (which the API does not route anyway).
 */
export async function probe(): Promise<boolean> {
  if (!navigator.onLine) {
    onlineStore.set(false);
    return false;
  }
  let reachable = false;
  try {
    const res = await fetch(`${env.apiBaseUrl}/api/v1/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(PROBE_TIMEOUT_MS),
    });
    // 429: the API itself answered, only too many apps behind this address are asking.
    reachable =
      res.status === 429 || (res.ok && ((await res.json()) as { status?: string }).status === "ok");
  } catch {
    reachable = false; // offline, timeout, or an HTML login page instead of JSON
  }
  onlineStore.set(reachable);
  return reachable;
}

/** Starts listening; returns a stop function. Called once from the app root. */
export function watchNetwork(): () => void {
  const onOnline = () => void probe();
  const onOffline = () => onlineStore.set(false);
  window.addEventListener("online", onOnline);
  window.addEventListener("offline", onOffline);
  const timer = setInterval(() => void probe(), PROBE_EVERY_MS);
  void probe();
  return () => {
    window.removeEventListener("online", onOnline);
    window.removeEventListener("offline", onOffline);
    clearInterval(timer);
  };
}

export function useOnlineStatus(): boolean {
  return useStore(onlineStore);
}
