import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { useRegisterSW } from "virtual:pwa-register/react";

import { useToast } from "./ui";

/** A new version waits until the user agrees, so a half-filled form is never reloaded away. */
export function UpdatePrompt() {
  const { t } = useTranslation();
  const { notify } = useToast();
  const {
    needRefresh: [needRefresh],
    updateServiceWorker,
  } = useRegisterSW();

  useEffect(() => {
    if (!needRefresh) return;
    notify(t("app.updateReady"), {
      sticky: true,
      action: { label: t("app.reload"), onClick: () => void updateServiceWorker(true) },
    });
  }, [needRefresh, notify, t, updateServiceWorker]);
  return null;
}
