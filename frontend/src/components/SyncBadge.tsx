import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { formatDateTime } from "../lib/format";
import { useOnlineStatus } from "../lib/network";
import { syncEngine } from "../sync/engine";
import { useSyncStatus } from "../sync/hooks";
import { Badge, Button, buttonClass, Dialog, Spinner } from "./ui";

/** Top-bar button: how much is waiting; opens the details with "Sync now". */
export function SyncBadge() {
  const { t, i18n } = useTranslation();
  const online = useOnlineStatus();
  const { pendingCount, failedCount, conflictCount, lastSyncedAt, syncing } = useSyncStatus();
  const [open, setOpen] = useState(false);
  const attention = failedCount + conflictCount;
  const summary = attention
    ? t("sync.needsAttention", { count: attention })
    : pendingCount
      ? t("sync.pendingCount", { count: pendingCount })
      : t("sync.upToDate");

  return (
    <>
      <button
        type="button"
        aria-label={`${t("sync.title")}: ${summary}`}
        onClick={() => setOpen(true)}
        className="flex min-h-touch min-w-touch items-center justify-center gap-1 rounded-control px-2 hover:bg-brand-soft"
      >
        {syncing ? <Spinner /> : <span aria-hidden="true">⇅</span>}
        {attention > 0 && <Badge tone="danger">{attention}</Badge>}
        {pendingCount > 0 && <Badge tone="warning">{pendingCount}</Badge>}
      </button>
      <Dialog
        open={open}
        title={t("sync.title")}
        onClose={() => setOpen(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>
              {t("common.close")}
            </Button>
            <Button loading={syncing} disabled={!online} onClick={() => void syncEngine.syncNow()}>
              {t("sync.now")}
            </Button>
          </>
        }
      >
        <p role="status">{summary}</p>
        <p className="text-muted">
          {lastSyncedAt
            ? t("sync.lastSynced", { time: formatDateTime(lastSyncedAt, i18n.language) })
            : t("sync.never")}
        </p>
        {!online && <p className="mt-2 text-warning">{t("sync.whenOnline")}</p>}
        <div className="mt-3 flex flex-wrap gap-2">
          {conflictCount > 0 && (
            <Link
              to="/conflicts"
              className={buttonClass("secondary")}
              onClick={() => setOpen(false)}
            >
              {t("conflicts.review")}
            </Link>
          )}
          <Link to="/more/sync" className={buttonClass("ghost")} onClick={() => setOpen(false)}>
            {t("diagnostics.title")}
          </Link>
        </div>
      </Dialog>
    </>
  );
}
