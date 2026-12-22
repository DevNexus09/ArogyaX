import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Alert, Button, Dialog } from "../components/ui";
import { useSyncStatus } from "../sync/hooks";
import { idleLockStore } from "./idle";

/** Logging out wipes this device, so unsynced work must be mentioned first. */
export function LogoutDialog({
  open,
  onClose,
  onLogout,
}: {
  open: boolean;
  onClose: () => void;
  onLogout: () => Promise<void>;
}) {
  const { t } = useTranslation();
  const { pendingCount, failedCount, conflictCount } = useSyncStatus();
  const [busy, setBusy] = useState(false);
  const unsynced = pendingCount + failedCount + conflictCount;
  return (
    <Dialog
      open={open}
      title={t("auth.logoutTitle")}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button
            variant="danger"
            loading={busy}
            onClick={() => {
              setBusy(true);
              void onLogout().finally(() => {
                idleLockStore.set(false);
                setBusy(false);
              });
            }}
          >
            {t("auth.logout")}
          </Button>
        </>
      }
    >
      <p>{t("auth.logoutText")}</p>
      {unsynced > 0 && (
        <div className="mt-3">
          <Alert tone="warning">{t("auth.logoutUnsynced", { count: unsynced })}</Alert>
        </div>
      )}
    </Dialog>
  );
}
