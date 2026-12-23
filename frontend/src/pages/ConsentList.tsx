import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { api, unwrap } from "../api/client";
import type { components } from "../api/schema";
import { Markdown } from "../components/Markdown";
import { OfflineNotice } from "../components/OfflineNotice";
import { Alert, Button, Checkbox, Spinner } from "../components/ui";
import { useOnlineStatus } from "../lib/network";

type ConsentState = components["schemas"]["ConsentState"];

/** Consent is decided on the server only: never queued offline, so what is shown is what holds. */
export function ConsentList() {
  const { t } = useTranslation();
  const online = useOnlineStatus();
  const queryClient = useQueryClient();
  const consents = useQuery({
    queryKey: ["consents"],
    queryFn: async () => unwrap(await api.GET("/api/v1/me/consents")),
    enabled: online,
  });
  const answer = useMutation({
    mutationFn: async ({ consent, granted }: { consent: ConsentState; granted: boolean }) => {
      // A grant refers to the text on screen; a revoke may refer to the one agreed to earlier.
      const version = granted ? consent.text?.version : consent.text_version;
      unwrap(
        await api.POST("/api/v1/me/consents", {
          body: { kind: consent.kind, granted, text_version: version ?? 1 },
        }),
      );
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["consents"] }),
  });

  if (!online) return <OfflineNotice />;
  if (consents.isError) {
    return (
      <div className="flex flex-col items-start gap-3">
        <Alert>{t("errors.network")}</Alert>
        <Button variant="secondary" onClick={() => void consents.refetch()}>
          {t("common.retry")}
        </Button>
      </div>
    );
  }
  if (!consents.data) return <Spinner label={t("common.loading")} />;
  return (
    <div className="flex flex-col gap-4">
      {answer.isError && <Alert>{t("errors.generic")}</Alert>}
      <ul className="flex flex-col divide-y divide-line">
        {consents.data.map((consent) => (
          <li key={consent.kind} className="py-3">
            <Checkbox
              label={t(`consents.${consent.kind}`)}
              hint={consent.text ? undefined : t("consents.notReady")}
              checked={consent.granted}
              // Without approved wording nothing can be agreed to, but revoking always works.
              disabled={answer.isPending || (!consent.text && !consent.granted)}
              onChange={(e) => answer.mutate({ consent, granted: e.target.checked })}
            />
            {consent.text && (
              <Markdown
                body={consent.text.body}
                lang={consent.text.locale}
                className="text-sm text-muted"
              />
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
