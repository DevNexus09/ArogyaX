import { useQuery } from "@tanstack/react-query";
import { useLiveQuery } from "dexie-react-hooks";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Page } from "../components/Page";
import { Alert, Badge, Button, Card, Spinner } from "../components/ui";
import { db } from "../db";
import { formatBytes, formatDateTime } from "../lib/format";
import { useOnlineStatus } from "../lib/network";
import { debugExport } from "../sync/diagnostics";
import { checkClock, syncEngine } from "../sync/engine";
import { useSyncStatus } from "../sync/hooks";
import { retryFailed } from "../sync/repository";

export const MAX_SKEW_MS = 5 * 60_000;

function Outbox() {
  const { t } = useTranslation();
  const ops = useLiveQuery(() => db.outbox.toArray());
  if (!ops) return <Spinner label={t("common.loading")} />;
  if (!ops.length) return <p className="text-muted">{t("diagnostics.outboxEmpty")}</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-line">
            {["table", "op", "status", "attempts", "lastError"].map((key) => (
              <th key={key} scope="col" className="py-2 pr-3">
                {t(`diagnostics.${key}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ops.map((op) => (
            <tr key={op.op_id}>
              <td className="py-2 pr-3">{op.table}</td>
              <td className="py-2 pr-3">{op.op}</td>
              <td className="py-2 pr-3">{op.status}</td>
              <td className="py-2 pr-3">{op.attempts}</td>
              <td className="py-2 pr-3 break-all">{op.last_error ?? "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Storage() {
  const { t, i18n } = useTranslation();
  const [refused, setRefused] = useState(false);
  const storage = useQuery({
    queryKey: ["storage"],
    networkMode: "always",
    queryFn: async () => ({
      estimate: (await navigator.storage?.estimate?.()) ?? null,
      persisted: (await navigator.storage?.persisted?.()) ?? false,
    }),
  });
  const { estimate, persisted } = storage.data ?? { estimate: null, persisted: false };
  return (
    <div className="flex flex-col items-start gap-3">
      <p>
        {estimate
          ? t("diagnostics.usage", {
              used: formatBytes(estimate.usage ?? 0, i18n.language),
              quota: formatBytes(estimate.quota ?? 0, i18n.language),
            })
          : t("diagnostics.usageUnknown")}
      </p>
      {persisted ? (
        <Badge tone="success">{t("diagnostics.persisted")}</Badge>
      ) : (
        <>
          <p className="text-muted">{t("diagnostics.persistText")}</p>
          <Button
            variant="secondary"
            disabled={!navigator.storage?.persist}
            onClick={() =>
              void navigator.storage.persist().then((ok) => {
                setRefused(!ok);
                void storage.refetch();
              })
            }
          >
            {t("diagnostics.persist")}
          </Button>
          {refused && <Alert tone="info">{t("diagnostics.persistRefused")}</Alert>}
        </>
      )}
    </div>
  );
}

function ClockWarning() {
  const { t } = useTranslation();
  const online = useOnlineStatus();
  useQuery({ queryKey: ["clock"], queryFn: checkClock, enabled: online });
  const skew = useLiveQuery(() => db.sync_state.get("clockSkewMs"))?.value ?? 0;
  if (Math.abs(skew) <= MAX_SKEW_MS) return null;
  return (
    <Alert tone="warning">
      {t(skew > 0 ? "diagnostics.clockAhead" : "diagnostics.clockBehind", {
        minutes: Math.round(Math.abs(skew) / 60_000),
      })}
    </Alert>
  );
}

export function DiagnosticsPage() {
  const { t, i18n } = useTranslation();
  const online = useOnlineStatus();
  const { failedCount, lastSyncedAt, syncing } = useSyncStatus();
  const cursor = useLiveQuery(() => db.sync_state.get("cursor"))?.value ?? 0;

  async function download() {
    const blob = new Blob([JSON.stringify(await debugExport(), null, 2)], {
      type: "application/json",
    });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "arogyax-sync-debug.json";
    link.click();
    URL.revokeObjectURL(link.href);
  }

  return (
    <Page title={t("diagnostics.title")}>
      <ClockWarning />
      <Card
        title={t("diagnostics.outbox")}
        actions={
          <div className="flex flex-wrap gap-2">
            {failedCount > 0 && (
              <Button variant="secondary" onClick={() => void retryFailed()}>
                {t("diagnostics.retryFailed")}
              </Button>
            )}
            <Button loading={syncing} disabled={!online} onClick={() => void syncEngine.syncNow()}>
              {t("sync.now")}
            </Button>
          </div>
        }
      >
        <Outbox />
        <p className="mt-3 text-sm text-muted">
          {lastSyncedAt
            ? t("sync.lastSynced", { time: formatDateTime(lastSyncedAt, i18n.language) })
            : t("sync.never")}{" "}
          · {t("diagnostics.cursor", { cursor })}
        </p>
      </Card>
      <Card title={t("diagnostics.storage")}>
        <Storage />
      </Card>
      <Card title={t("diagnostics.debug")}>
        <p className="mb-3 text-muted">{t("diagnostics.debugText")}</p>
        <Button variant="secondary" onClick={() => void download()}>
          {t("diagnostics.export")}
        </Button>
      </Card>
    </Page>
  );
}
