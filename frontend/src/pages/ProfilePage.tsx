import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Navigate } from "react-router";

import { Page } from "../components/Page";
import { Button, Card, Dialog, Spinner, StatusChip } from "../components/ui";
import { formatNumber } from "../lib/format";
import { ageYears, bmi } from "../lib/health";
import { useDraft } from "../security/draft";
import { chipKind, useConflicts, useProfile } from "../sync/hooks";
import { localWrite, resolveConflict, type Conflict } from "../sync/repository";
import type { Row } from "../sync/tables";
import { useToast } from "../components/ui";
import { ConflictTable } from "./ConflictTable";
import { ProfileForm } from "./ProfileForm";

function Details({ profile }: { profile: Row<"patient_profiles"> }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const age = ageYears(profile.date_of_birth);
  const index = bmi(profile.height_cm, profile.weight_kg);
  const number = (value: number | null) => (value === null ? null : formatNumber(value, lang));
  const rows: [string, string | null][] = [
    ["full_name", profile.full_name],
    ["age", number(age)],
    ["sex", t(`profile.sexes.${profile.sex}`)],
    ["height_cm", number(profile.height_cm)],
    ["weight_kg", number(profile.weight_kg)],
    ["bmi", number(index)],
    ["district", profile.district],
    ["phone", profile.phone],
    ["emergency_contact_name", profile.emergency_contact_name],
    ["emergency_contact_phone", profile.emergency_contact_phone],
    ["known_conditions", profile.known_conditions.join(", ")],
    ["allergies", profile.allergies.join(", ")],
    ["preferred_reply_script", t(`profile.scripts.${profile.preferred_reply_script}`)],
  ];
  return (
    <Card>
      <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
        {rows.map(([key, value]) => (
          <div key={key}>
            <dt className="text-sm text-muted">{t(`profile.${key}`)}</dt>
            <dd className="font-medium break-words">{value || t("common.notGiven")}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

function ConflictDialog({ conflict }: { conflict: Conflict }) {
  const { t } = useTranslation();
  const [later, setLater] = useState(false);
  return (
    <Dialog
      open={!later}
      title={t("profile.conflictTitle")}
      onClose={() => setLater(true)}
      footer={
        <>
          <Button variant="ghost" onClick={() => setLater(true)}>
            {t("common.later")}
          </Button>
          <Button
            variant="secondary"
            onClick={() => void resolveConflict(conflict, { kind: "server" })}
          >
            {t("conflicts.useServer")}
          </Button>
          <Button onClick={() => void resolveConflict(conflict, { kind: "mine" })}>
            {t("conflicts.keepMine")}
          </Button>
        </>
      }
    >
      <p className="mb-3">{t("profile.conflictText")}</p>
      <ConflictTable conflict={conflict} />
    </Dialog>
  );
}

export function ProfilePage() {
  const { t } = useTranslation();
  const { notify } = useToast();
  const profile = useProfile();
  const conflict = useConflicts()?.find((c) => c.table === "patient_profiles");
  // The row as it was when editing began; null = not editing.
  const [editing, setEditing] = useState<Row<"patient_profiles"> | null>(null);
  useDraft("profile-editing", editing, setEditing);

  if (profile === undefined) return <Spinner label={t("common.loading")} />;
  if (profile === null) return <Navigate to="/onboarding" replace />;

  return (
    <Page
      title={t("profile.title")}
      actions={
        !editing && (
          <div className="flex items-center gap-3">
            <StatusChip kind={chipKind(profile._sync.status)} />
            <Button variant="secondary" onClick={() => setEditing(profile)}>
              {t("common.edit")}
            </Button>
          </div>
        )
      }
    >
      {editing ? (
        <ProfileForm
          initial={editing}
          submitLabel={t("common.save")}
          onCancel={() => setEditing(null)}
          onSubmit={async (fields) => {
            await localWrite("patient_profiles", { id: editing.id, ...fields }, { seen: editing });
            setEditing(null);
            notify(t("common.savedLocally"));
          }}
        />
      ) : (
        <>
          <Details profile={profile} />
          {conflict && <ConflictDialog key={conflict.op_id} conflict={conflict} />}
        </>
      )}
    </Page>
  );
}
