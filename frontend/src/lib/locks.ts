import { db } from "../db";

const LEASE_MS = 30_000;
const POLL_MS = 150;

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/**
 * Runs `fn` while no other tab of this app holds the same lock.
 *
 * Uses the Web Locks API. Where it is missing the fallback is a lease row in IndexedDB rather than
 * BroadcastChannel leader election: taking it is a single atomic transaction, and a tab that dies
 * simply lets the lease run out.
 */
export async function withLock<T>(name: string, fn: () => Promise<T>): Promise<T> {
  if (navigator.locks) return navigator.locks.request(name, fn) as Promise<T>;
  return withLease(name, fn);
}

async function withLease<T>(name: string, fn: () => Promise<T>): Promise<T> {
  const key = `lease:${name}`;
  const owner = crypto.randomUUID();
  const take = () =>
    db.transaction("rw", db.leases, async () => {
      const held = await db.leases.get(key);
      if (held && held.owner !== owner && held.expires > Date.now()) return false;
      await db.leases.put({ key, owner, expires: Date.now() + LEASE_MS });
      return true;
    });
  while (!(await take())) await sleep(POLL_MS);
  const renew = setInterval(() => void take(), LEASE_MS / 3);
  try {
    return await fn();
  } finally {
    clearInterval(renew);
    await db.transaction("rw", db.leases, async () => {
      if ((await db.leases.get(key))?.owner === owner) await db.leases.delete(key);
    });
  }
}
