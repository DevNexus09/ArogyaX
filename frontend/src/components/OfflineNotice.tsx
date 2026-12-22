import { useTranslation } from "react-i18next";

import { probe } from "../lib/network";
import { Button, EmptyState } from "./ui";

/** Shown in place of a page or section that cannot work without a connection. */
export function OfflineNotice() {
  const { t } = useTranslation();
  return (
    <EmptyState
      title={t("offline.title")}
      description={t("offline.text")}
      action={
        <Button variant="secondary" onClick={() => void probe()}>
          {t("common.retry")}
        </Button>
      }
    />
  );
}
