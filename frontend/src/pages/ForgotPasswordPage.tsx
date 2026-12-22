import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { publicApi, unwrap } from "../api/client";
import { Page } from "../components/Page";
import { Alert, Button, Card, TextField } from "../components/ui";
import { errorKeys } from "../lib/api-errors";
import { emailError } from "../lib/validation";

export function ForgotPasswordPage() {
  const { t } = useTranslation();
  const [email, setEmail] = useState("");
  const [error, setError] = useState<{ form?: string; email?: string }>({});
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const problem = emailError(email);
    setError({ email: problem });
    if (problem) return;
    setBusy(true);
    try {
      unwrap(await publicApi.POST("/api/v1/auth/forgot-password", { body: { email } }));
      setSent(true);
    } catch (cause) {
      setError({ form: errorKeys(cause).form ?? "errors.generic" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page title={t("auth.forgot")}>
      {sent ? (
        // Deliberately the same whether or not the account exists.
        <Alert tone="success">{t("auth.resetSent")}</Alert>
      ) : (
        <Card className="max-w-md">
          <form noValidate onSubmit={(e) => void submit(e)} className="flex flex-col gap-4">
            {error.form && <Alert>{t(error.form)}</Alert>}
            <TextField
              label={t("auth.email")}
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              error={error.email && t(error.email)}
            />
            <Button type="submit" loading={busy}>
              {t("auth.sendReset")}
            </Button>
          </form>
        </Card>
      )}
    </Page>
  );
}
