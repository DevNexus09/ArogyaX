import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";

import { ApiFailure, publicApi, unwrap } from "../api/client";
import { Page } from "../components/Page";
import { Alert, Button, buttonClass, Card, TextField } from "../components/ui";
import { errorKeys } from "../lib/api-errors";
import { PASSWORD_MIN, passwordError, type Errors } from "../lib/validation";

export function ResetPasswordPage() {
  const { t } = useTranslation();
  const token = useSearchParams()[0].get("token") ?? "";
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [errors, setErrors] = useState<Errors>(token ? {} : { form: "errors.badLink" });
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const problems: Errors = {
      password: passwordError(password),
      repeat: password === repeat ? undefined : "errors.passwordRepeat",
    };
    setErrors(problems);
    if (Object.values(problems).some(Boolean)) return;
    setBusy(true);
    try {
      unwrap(
        await publicApi.POST("/api/v1/auth/reset-password", {
          body: { token, new_password: password },
        }),
      );
      setDone(true);
    } catch (cause) {
      if (cause instanceof ApiFailure && cause.status === 400) {
        setErrors({ form: "errors.badLink" });
      } else {
        const { form, fields } = errorKeys(cause);
        setErrors({ ...fields, form });
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <Page title={t("auth.resetTitle")}>
      {done ? (
        <>
          <Alert tone="success">{t("auth.resetDone")}</Alert>
          <Link to="/login" className={buttonClass("primary", "self-start")}>
            {t("auth.login")}
          </Link>
        </>
      ) : (
        <Card className="max-w-md">
          <form noValidate onSubmit={(e) => void submit(e)} className="flex flex-col gap-4">
            {errors.form && <Alert>{t(errors.form)}</Alert>}
            <TextField
              label={t("auth.newPassword")}
              type="password"
              autoComplete="new-password"
              hint={t("auth.passwordHint", { min: PASSWORD_MIN })}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              error={errors.password && t(errors.password, { min: PASSWORD_MIN })}
            />
            <TextField
              label={t("auth.passwordRepeat")}
              type="password"
              autoComplete="new-password"
              value={repeat}
              onChange={(e) => setRepeat(e.target.value)}
              error={errors.repeat && t(errors.repeat)}
            />
            <Button type="submit" loading={busy} disabled={!token}>
              {t("auth.resetTitle")}
            </Button>
          </form>
        </Card>
      )}
    </Page>
  );
}
