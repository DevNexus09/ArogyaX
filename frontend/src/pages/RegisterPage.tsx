import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { ApiFailure, publicApi, unwrap } from "../api/client";
import { Page } from "../components/Page";
import { Alert, Button, Card, TextField } from "../components/ui";
import { errorKeys } from "../lib/api-errors";
import { emailError, PASSWORD_MIN, passwordError, type Errors } from "../lib/validation";

export function RegisterPage() {
  const { t, i18n } = useTranslation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [sentTo, setSentTo] = useState<string>();

  async function submit(e: FormEvent) {
    e.preventDefault();
    const problems: Errors = {
      email: emailError(email),
      password: passwordError(password, email),
      repeat: password === repeat ? undefined : "errors.passwordRepeat",
    };
    setErrors(problems);
    setFormError(undefined);
    if (Object.values(problems).some(Boolean)) return;
    setBusy(true);
    try {
      const locale = i18n.language === "en" ? "en" : "bn";
      unwrap(await publicApi.POST("/api/v1/auth/register", { body: { email, password, locale } }));
      setSentTo(email);
    } catch (cause) {
      if (cause instanceof ApiFailure && cause.status === 409) {
        setErrors({ email: "errors.emailTaken" });
      } else {
        const { form, fields } = errorKeys(cause);
        setErrors(fields);
        setFormError(form);
      }
    } finally {
      setBusy(false);
    }
  }

  if (sentTo) {
    return (
      <Page title={t("auth.checkEmail")}>
        <Alert tone="success">{t("auth.verificationSent", { email: sentTo })}</Alert>
        <Link className="text-brand underline" to="/login">
          {t("auth.login")}
        </Link>
      </Page>
    );
  }

  return (
    <Page title={t("auth.register")}>
      <Card className="max-w-md">
        <form noValidate onSubmit={(e) => void submit(e)} className="flex flex-col gap-4">
          {formError && <Alert>{t(formError)}</Alert>}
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
          <Button type="submit" loading={busy}>
            {t("auth.register")}
          </Button>
          <Link className="py-2 text-brand underline" to="/login">
            {t("auth.haveAccount")}
          </Link>
        </form>
      </Card>
    </Page>
  );
}
