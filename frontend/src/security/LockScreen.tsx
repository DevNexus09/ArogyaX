import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiFailure } from "../api/client";
import { logout, reauthenticate } from "../auth/session";
import logo from "../assets/logo.svg";
import { Alert, Button, TextField } from "../components/ui";
import { useOnlineStatus } from "../lib/network";
import { useStore } from "../lib/store";
import { asciiDigits } from "../lib/validation";
import { hasPinStore, pinWaitMs, unlockWithPin } from "./crypto";
import { markActive, releaseIdleLock } from "./idle";
import { LogoutDialog } from "./LogoutDialog";

/** With a PIN: the PIN. Without: the password if online, or just "continue" if offline. */
export function LockScreen() {
  const { t } = useTranslation();
  const hasPin = useStore(hasPinStore);
  const online = useOnlineStatus();
  const [secret, setSecret] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [leaving, setLeaving] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      if (hasPin) {
        // Before unlocking: the idle watch restarts with the key and must not see the old time.
        markActive();
        const wait = await pinWaitMs();
        if (wait > 0) setError(t("lock.wait", { seconds: Math.ceil(wait / 1000) }));
        else if (await unlockWithPin(asciiDigits(secret))) releaseIdleLock();
        else setError(t("lock.wrongPin"));
      } else {
        if (online) await reauthenticate(secret);
        releaseIdleLock();
      }
    } catch (cause) {
      const wrong = cause instanceof ApiFailure && cause.status === 401;
      setError(t(wrong ? "lock.wrongPassword" : "errors.network"));
    } finally {
      setBusy(false);
      setSecret("");
    }
  }

  const needsSecret = hasPin || online;
  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center gap-5 p-6">
      <img src={logo} alt="" className="size-14 self-center" />
      <h1 className="text-center text-2xl font-semibold">{t("lock.title")}</h1>
      <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-4">
        {error && !needsSecret && <Alert>{error}</Alert>}
        {needsSecret ? (
          <TextField
            label={t(hasPin ? "lock.pin" : "auth.password")}
            type="password"
            inputMode={hasPin ? "numeric" : undefined}
            autoComplete={hasPin ? "off" : "current-password"}
            value={secret}
            onChange={(e) => setSecret(e.target.value)}
            error={error}
            required
          />
        ) : (
          <p className="text-muted">{t("lock.offlineNoPin")}</p>
        )}
        <Button type="submit" loading={busy}>
          {t(needsSecret ? "lock.unlock" : "lock.continue")}
        </Button>
      </form>
      <Button variant="ghost" onClick={() => setLeaving(true)}>
        {t(hasPin ? "lock.forgotPin" : "auth.logout")}
      </Button>
      <LogoutDialog open={leaving} onClose={() => setLeaving(false)} onLogout={() => logout()} />
    </main>
  );
}
