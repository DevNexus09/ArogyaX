import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { Alert, Button, Card, Select, TextField } from "../components/ui";
import { asciiDigits, normalizeBdPhone, profileErrors, splitList } from "../lib/validation";
import { useDraft } from "../security/draft";
import type { ProfileFields } from "../sync/tables";

const SEXES = ["undisclosed", "female", "male", "other"] as const;
export const REPLY_SCRIPTS = ["mirror", "bn", "banglish", "en"] as const;

type TextKey = Exclude<keyof ProfileFields, "sex" | "preferred_reply_script">;

function toText(profile: ProfileFields | null): Record<TextKey, string> {
  return {
    full_name: profile?.full_name ?? "",
    date_of_birth: profile?.date_of_birth ?? "",
    height_cm: profile?.height_cm?.toString() ?? "",
    weight_kg: profile?.weight_kg?.toString() ?? "",
    district: profile?.district ?? "",
    phone: profile?.phone ?? "",
    emergency_contact_name: profile?.emergency_contact_name ?? "",
    emergency_contact_phone: profile?.emergency_contact_phone ?? "",
    known_conditions: profile?.known_conditions.join(", ") ?? "",
    allergies: profile?.allergies.join(", ") ?? "",
  };
}

const textOrNull = (s: string) => s.trim() || null;
const numberOrNull = (s: string) => (s.trim() ? Number(asciiDigits(s)) : null);
const phoneOrNull = (s: string) => (s.trim() ? (normalizeBdPhone(s) ?? s.trim()) : null);

/** Edits a snapshot: changes arriving by sync while typing do not touch the form. */
export function ProfileForm({
  initial,
  submitLabel,
  onSubmit,
  onCancel,
}: {
  initial: ProfileFields | null;
  submitLabel: string;
  onSubmit: (fields: ProfileFields) => Promise<void>;
  onCancel?: () => void;
}) {
  const { t } = useTranslation();
  const [text, setText] = useState(() => toText(initial));
  const [sex, setSex] = useState<ProfileFields["sex"]>(initial?.sex ?? "undisclosed");
  const [script, setScript] = useState<ProfileFields["preferred_reply_script"]>(
    initial?.preferred_reply_script ?? "mirror",
  );
  const [errors, setErrors] = useState<ReturnType<typeof profileErrors>>({});
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  useDraft("profile-form", { text, sex, script }, (draft) => {
    setText(draft.text);
    setSex(draft.sex);
    setScript(draft.script);
  });

  async function submit(e: FormEvent) {
    e.preventDefault();
    const fields: ProfileFields = {
      full_name: textOrNull(text.full_name),
      date_of_birth: text.date_of_birth || null,
      sex,
      height_cm: numberOrNull(text.height_cm),
      weight_kg: numberOrNull(text.weight_kg),
      district: textOrNull(text.district),
      phone: phoneOrNull(text.phone),
      emergency_contact_name: textOrNull(text.emergency_contact_name),
      emergency_contact_phone: phoneOrNull(text.emergency_contact_phone),
      known_conditions: splitList(text.known_conditions),
      allergies: splitList(text.allergies),
      preferred_reply_script: script,
    };
    const problems = profileErrors(fields);
    setErrors(problems);
    setFailed(false);
    if (Object.keys(problems).length) return;
    setBusy(true);
    try {
      await onSubmit(fields);
    } catch {
      setFailed(true); // the local write failed, e.g. storage is full
    } finally {
      setBusy(false);
    }
  }

  const field = (key: TextKey, props: Partial<Parameters<typeof TextField>[0]> = {}) => (
    <TextField
      label={t(`profile.${key}`)}
      value={text[key]}
      onChange={(e) => setText((all) => ({ ...all, [key]: e.target.value }))}
      error={errors[key] && t(errors[key])}
      {...props}
    />
  );

  return (
    <form noValidate onSubmit={(e) => void submit(e)} className="flex flex-col gap-5">
      {failed && <Alert>{t("errors.storage")}</Alert>}
      <Card title={t("profile.about")}>
        <div className="grid gap-4 sm:grid-cols-2">
          {field("full_name", { autoComplete: "name", maxLength: 120 })}
          {field("date_of_birth", { type: "date", min: "1900-01-01" })}
          <Select
            label={t("profile.sex")}
            value={sex}
            onChange={(e) => setSex(e.target.value as ProfileFields["sex"])}
            options={SEXES.map((value) => ({ value, label: t(`profile.sexes.${value}`) }))}
          />
          {field("district", { maxLength: 64 })}
          {field("phone", { type: "tel", autoComplete: "tel", hint: t("profile.phoneHint") })}
        </div>
      </Card>
      <Card title={t("profile.health")}>
        <div className="grid gap-4 sm:grid-cols-2">
          {field("height_cm", { inputMode: "decimal" })}
          {field("weight_kg", { inputMode: "decimal" })}
          {field("known_conditions", { hint: t("profile.listHint") })}
          {field("allergies", { hint: t("profile.listHint") })}
        </div>
      </Card>
      <Card title={t("profile.emergency")}>
        <div className="grid gap-4 sm:grid-cols-2">
          {field("emergency_contact_name", { maxLength: 120 })}
          {field("emergency_contact_phone", { type: "tel", hint: t("profile.phoneHint") })}
        </div>
      </Card>
      <Card title={t("profile.assistant")}>
        <Select
          label={t("profile.preferred_reply_script")}
          value={script}
          onChange={(e) => setScript(e.target.value as ProfileFields["preferred_reply_script"])}
          options={REPLY_SCRIPTS.map((value) => ({ value, label: t(`profile.scripts.${value}`) }))}
        />
      </Card>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" loading={busy}>
          {submitLabel}
        </Button>
        {onCancel && (
          <Button variant="secondary" onClick={onCancel}>
            {t("common.cancel")}
          </Button>
        )}
      </div>
    </form>
  );
}
