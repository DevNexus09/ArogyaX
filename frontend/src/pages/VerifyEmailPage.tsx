import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";

import { ApiFailure, publicApi, unwrap } from "../api/client";
import { Page } from "../components/Page";
import { Alert, Button, buttonClass, Spinner } from "../components/ui";

export function VerifyEmailPage() {
  const { t } = useTranslation();
  const token = useSearchParams()[0].get("token") ?? "";
  // Verifying twice is harmless on the server, so a query (with retry) fits.
  const check = useQuery({
    queryKey: ["verify-email", token],
    queryFn: async () =>
      unwrap(await publicApi.POST("/api/v1/auth/verify-email", { body: { token } })),
    enabled: token !== "",
    retry: false,
    staleTime: Infinity,
  });
  const badLink = !token || (check.error instanceof ApiFailure && check.error.status < 500);
  return (
    <Page title={t("auth.verifyTitle")}>
      {check.isLoading && <Spinner label={t("common.loading")} />}
      {check.isSuccess && (
        <>
          <Alert tone="success">{t("auth.verified")}</Alert>
          <Link to="/login" className={buttonClass("primary", "self-start")}>
            {t("auth.login")}
          </Link>
        </>
      )}
      {(!token || check.isError) && (
        <>
          <Alert>{t(badLink ? "errors.badLink" : "errors.network")}</Alert>
          {!badLink && (
            <Button className="self-start" onClick={() => void check.refetch()}>
              {t("common.retry")}
            </Button>
          )}
        </>
      )}
    </Page>
  );
}
