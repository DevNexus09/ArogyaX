import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, Navigate, useLocation, useNavigate } from "react-router";

import { ApiFailure } from "../api/client";
import { authStore } from "../auth/session";
import { useAuth } from "../auth/useAuth";
import { Page } from "../components/Page";
import { Alert, Button, Card, Dialog, TextField } from "../components/ui";
import { db } from "../db";
import { errorKeys } from "../lib/api-errors";
import { useStore } from "../lib/store";
import { emailError } from "../lib/validation";
import { releaseIdleLock } from "../security/idle";
import { syncEngine } from "../sync/engine";

/** Patients without a profile are taken to onboarding, once we know what the server has. */
async function landingPage(role: string, from: string): Promise<string> {
  const synced = await syncEngine.syncNow();
  if (role !== "patient" || !synced) return from;
  return (await db.profile.count()) ? from : "/onboarding";
}

export function LoginPage() {
  const { t } = useTranslation();
  const { user, login } = useAuth();
  const auth = useStore(authStore);
  const lastUser = auth.status === "signedOut" ? auth.lastUser : null;
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/";
  const [email, setEmail] = useState(lastUser?.email ?? "");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<{ form?: string; email?: string; password?: string }>({});
  const [busy, setBusy] = useState(false);
  const [wouldDelete, setWouldDelete] = useState(0); // unsynced changes of the previous person

  if (user && !busy) return <Navigate to={from} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    const problems = {
      email: emailError(email),
      password: password ? undefined : "errors.required",
    };
    setErrors(problems);
    if (problems.email || problems.password) return;
    if (lastUser && lastUser.email.toLowerCase() !== email.toLowerCase()) {
      const unsynced = await db.outbox.count(); // includes failed changes and open conflicts
      if (unsynced) return setWouldDelete(unsynced);
    }
    await send();
  }

  async function send() {
    setWouldDelete(0);
    setBusy(true);
    try {
      releaseIdleLock(); // a fresh login is activity
      const loggedIn = await login(email, password);
      await navigate(await landingPage(loggedIn.role, from), { replace: true });
    } catch (cause) {
      const status = cause instanceof ApiFailure ? cause.status : 0;
      if (status === 401) setErrors({ form: "errors.login" });
      else if (status === 403) setErrors({ form: "errors.notActive" });
      else setErrors({ form: errorKeys(cause).form ?? "errors.generic" });
      // Not after a success: the redirect above would beat the navigation to the landing page.
      setBusy(false);
    }
  }

  return (
    <Page title={t("auth.login")}>
      {lastUser && <Alert tone="info">{t("auth.expired")}</Alert>}
      <Card className="max-w-md">
        <form noValidate onSubmit={(e) => void submit(e)} className="flex flex-col gap-4">
          {errors.form && <Alert>{t(errors.form)}</Alert>}
          <TextField
            label={t("auth.email")}
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            error={errors.email && t(errors.email)}
          />
          <TextField
            label={t("auth.password")}
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            error={errors.password && t(errors.password)}
          />
          <Button type="submit" loading={busy}>
            {t("auth.login")}
          </Button>
          <div className="flex flex-wrap justify-between gap-x-4">
            <Link className="py-2 text-brand underline" to="/forgot-password">
              {t("auth.forgot")}
            </Link>
            <Link className="py-2 text-brand underline" to="/register">
              {t("auth.register")}
            </Link>
          </div>
        </form>
      </Card>
      <Dialog
        open={wouldDelete > 0}
        title={t("auth.otherAccountTitle")}
        onClose={() => setWouldDelete(0)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setWouldDelete(0)}>
              {t("common.cancel")}
            </Button>
            <Button variant="danger" onClick={() => void send()}>
              {t("auth.otherAccountConfirm")}
            </Button>
          </>
        }
      >
        <p>{t("auth.otherAccountText", { email: lastUser?.email, count: wouldDelete })}</p>
      </Dialog>
    </Page>
  );
}
