import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { ApiFailure } from "../../api/client";
import { OfflineNotice } from "../../components/OfflineNotice";
import { Alert, Button, Spinner } from "../../components/ui";
import { errorKeys } from "../../lib/api-errors";
import { useOnlineStatus } from "../../lib/network";

/** Reviewing is online only: a decision must be made on the server's current wording. */
export function Loaded<T>({
  query,
  children,
}: {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
}) {
  const { t } = useTranslation();
  const online = useOnlineStatus();
  if (!online) return <OfflineNotice />;
  if (query.data !== undefined) return children(query.data);
  if (!query.isError) return <Spinner label={t("common.loading")} />;
  const { error } = query;
  const notFound = error instanceof ApiFailure && error.status === 404;
  return (
    <div className="flex flex-col items-start gap-3">
      <Alert>{t(notFound ? "review.notFound" : (errorKeys(error).form ?? "errors.generic"))}</Alert>
      <Button variant="secondary" onClick={() => void query.refetch()}>
        {t("common.retry")}
      </Button>
    </div>
  );
}
