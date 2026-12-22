import { dropAccessToken } from "../auth/session";
import { createStore } from "../lib/store";
import { hasPinStore, keyStateStore, lockKey } from "./crypto";

export const IDLE_LOCK_MS = 10 * 60_000;
const CHECK_EVERY_MS = 10_000;
const LAST_ACTIVE = "arogyax.lastActive"; // a timestamp only, so localStorage is fine

/** True when the screen is locked for being idle and no PIN is set (then: password if online). */
export const idleLockStore = createStore<boolean>(false);

function lastActive(): number {
  return Number(localStorage.getItem(LAST_ACTIVE)) || Date.now();
}

export function markActive(now = Date.now()): void {
  localStorage.setItem(LAST_ACTIVE, String(now));
}

export function lockIfIdle(now = Date.now()): boolean {
  if (keyStateStore.get() !== "ready" || idleLockStore.get()) return false;
  if (now - lastActive() < IDLE_LOCK_MS) return false;
  lockNow();
  return true;
}

export function lockNow(): void {
  markActive(1); // long ago: a reload, or another tab, must lock too
  dropAccessToken();
  if (hasPinStore.get()) lockKey();
  else idleLockStore.set(true);
}

export function releaseIdleLock(): void {
  markActive();
  idleLockStore.set(false);
}

/** Watches for inactivity while someone is logged in. Returns a stop function. */
export function watchIdle(): () => void {
  if (!lockIfIdle()) markActive(); // reopened after the timeout: locked straight away
  let last = 0;
  const onActivity = () => {
    const now = Date.now();
    // Check first: the tap that wakes an idle phone must not count as "still here".
    if (lockIfIdle(now) || now - last < 1000) return;
    last = now;
    markActive(now);
  };
  const events = ["pointerdown", "keydown", "scroll", "visibilitychange"] as const;
  for (const name of events) document.addEventListener(name, onActivity, { passive: true });
  const timer = setInterval(() => lockIfIdle(), CHECK_EVERY_MS);
  return () => {
    for (const name of events) document.removeEventListener(name, onActivity);
    clearInterval(timer);
  };
}
