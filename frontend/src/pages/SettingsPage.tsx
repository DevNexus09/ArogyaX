import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { api, unwrap } from "../api/client";
import { useAuth } from "../auth/useAuth";
import { OfflineNotice } from "../components/OfflineNotice";
import { Page } from "../components/Page";
import { Alert, Button, Card, RadioGroup, Select, Spinner, useToast } from "../components/ui";
import { setLanguage, type Language } from "../i18n";
import { formatDateTime } from "../lib/format";
import { useOnlineStatus } from "../lib/network";
import { lockNow } from "../security/idle";
import { LogoutDialog } from "../security/LogoutDialog";
import { useProfile } from "../sync/hooks";
import { localWrite } from "../sync/repository";
import type { ProfileFields } from "../sync/tables";
import { ConsentList } from "./ConsentList";
import { PinSettings } from "./PinSettings";
import { REPLY_SCRIPTS } from "./ProfileForm";

function Sessions() {
  const { t, i18n } = useTranslation();
  const online = useOnlineStatus();
  const queryClient = useQueryClient();
  const sessions = useQuery({
    queryKey: ["sessions"],
    queryFn: async () => unwrap(await api.GET("/api/v1/me/sessions")),
    enabled: online,
  });
  const revoke = useMutation({
    mutationFn: async (familyId: string) =>
      unwrap(
        await api.DELETE("/api/v1/me/sessions/{family_id}", {
          params: { path: { family_id: familyId } },
        }),
      ),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["sessions"] }),
  });
  if (!online) return <OfflineNotice />;
  if (sessions.isError || revoke.isError) return <Alert>{t("errors.network")}</Alert>;
  if (!sessions.data) return <Spinner label={t("common.loading")} />;
  return (
    <ul className="flex flex-col divide-y divide-line">
      {sessions.data.map((s) => {
        const name = s.device_label ?? t("settings.unknownDevice");
        return (
          <li key={s.family_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div>
              <p className="font-medium">{name}</p>
              <p className="text-sm text-muted">
                {t("settings.lastUsed", { time: formatDateTime(s.last_used_at, i18n.language) })}
              </p>
            </div>
            <Button
              variant="secondary"
              aria-label={`${t("settings.endSession")}: ${name}`}
              disabled={revoke.isPending}
              onClick={() => revoke.mutate(s.family_id)}
            >
              {t("settings.endSession")}
            </Button>
          </li>
        );
      })}
    </ul>
  );
}

export function SettingsPage() {
  const { t, i18n } = useTranslation();
  const { logout, user } = useAuth();
  const { notify } = useToast();
  const profile = useProfile();
  const [leaving, setLeaving] = useState(false);

  return (
    <Page title={t("settings.title")}>
      <Card title={t("settings.preferences")}>
        <div className="flex flex-col gap-4">
          <RadioGroup<Language>
            label={t("settings.language")}
            value={i18n.language as Language}
            onChange={setLanguage}
            options={[
              { value: "bn", label: "বাংলা" },
              { value: "en", label: "English" },
            ]}
          />
          {profile && (
            <Select
              label={t("profile.preferred_reply_script")}
              value={profile.preferred_reply_script}
              onChange={(e) =>
                void localWrite(
                  "patient_profiles",
                  {
                    id: profile.id,
                    preferred_reply_script: e.target
                      .value as ProfileFields["preferred_reply_script"],
                  },
                  { seen: profile },
                ).then(() => notify(t("common.savedLocally")))
              }
              options={REPLY_SCRIPTS.map((value) => ({
                value,
                label: t(`profile.scripts.${value}`),
              }))}
            />
          )}
        </div>
      </Card>
      <Card title={t("consents.title")}>
        <ConsentList />
      </Card>
      <Card title={t("pin.title")}>
        <PinSettings />
        <Button variant="ghost" className="mt-3" onClick={lockNow}>
          {t("lock.now")}
        </Button>
      </Card>
      <Card title={t("settings.sessions")}>
        <Sessions />
      </Card>
      <Card title={t("settings.account")}>
        <p className="mb-3 break-words text-muted">{user?.email}</p>
        <Button variant="danger" onClick={() => setLeaving(true)}>
          {t("auth.logout")}
        </Button>
      </Card>
      <LogoutDialog open={leaving} onClose={() => setLeaving(false)} onLogout={() => logout()} />
    </Page>
  );
}
