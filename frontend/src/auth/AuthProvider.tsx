import { useQueryClient } from "@tanstack/react-query";
import { useEffect, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { Spinner } from "../components/ui";
import { useStore } from "../lib/store";
import { keyStateStore } from "../security/crypto";
import { idleLockStore, watchIdle } from "../security/idle";
import { LockScreen } from "../security/LockScreen";
import { syncEngine } from "../sync/engine";
import { authStore, onAuthChangeElsewhere, restoreSession } from "./session";

/** Restores the session, shows the lock screen when needed, and runs sync while logged in. */
export function AuthProvider({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const auth = useStore(authStore);
  const keyState = useStore(keyStateStore);
  const idleLocked = useStore(idleLockStore);
  const queryClient = useQueryClient();

  const signedIn = auth.status === "signedIn";
  const locked = keyState === "locked" || (signedIn && idleLocked);
  const active = signedIn && !locked && keyState === "ready";

  useEffect(() => {
    void restoreSession();
    return onAuthChangeElsewhere(() => window.location.reload());
  }, []);

  useEffect(() => {
    if (!active) return;
    const stopIdle = watchIdle();
    syncEngine.start();
    return () => {
      stopIdle();
      syncEngine.stop();
      queryClient.clear(); // nothing personal stays in memory after lock or logout
    };
  }, [active, queryClient]);

  if (auth.status === "loading") {
    return (
      <div className="flex min-h-dvh items-center justify-center">
        <Spinner label={t("common.loading")} />
      </div>
    );
  }
  if (locked) return <LockScreen />;
  return children;
}
