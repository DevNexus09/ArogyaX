import { useEffect, useRef } from "react";

import type { Sealed } from "../db";
import { keyStateStore, openValue, sealValue } from "./crypto";
import { idleLockStore } from "./idle";

/** Encrypted, in memory only. shortcut: a page reload drops them, store in Dexie if users ask. */
const drafts = new Map<string, Sealed>();
const newest = new Map<string, number>();
let runs = 0;

const isLocked = () => idleLockStore.get() || keyStateStore.get() === "locked";

function discard(key: string) {
  drafts.delete(key);
  newest.delete(key);
}

async function keep(key: string, value: unknown): Promise<void> {
  const run = ++runs;
  newest.set(key, run);
  try {
    const sealed = await sealValue("draft", key, value);
    if (newest.get(key) === run) drafts.set(key, sealed);
  } catch {
    // Locked meanwhile: the previous keystroke's draft stands.
  }
}

/**
 * Carries a half-filled form over the lock screen, which removes the page (and so the text) from
 * view and memory. Leaving the form in any other way drops the draft. `value` must be plain JSON.
 */
export function useDraft<T>(key: string, value: T, restore: (value: T) => void): void {
  const onRestore = useRef(restore);
  useEffect(() => {
    onRestore.current = restore;
  });

  useEffect(() => {
    const sealed = drafts.get(key);
    if (sealed) {
      // Fails when the key changed, i.e. someone else logged in: then it is not theirs to see.
      openValue<T>("draft", key, sealed).then(
        (saved) => onRestore.current(saved),
        () => undefined,
      );
    }
    return () => {
      if (!isLocked()) discard(key);
    };
  }, [key]);

  const json = JSON.stringify(value);
  useEffect(() => void keep(key, JSON.parse(json)), [key, json]);
}
