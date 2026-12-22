import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { announceAuthChange } from "../auth/session";
import { Alert, Button, TextField, useToast } from "../components/ui";
import { useStore } from "../lib/store";
import { asciiDigits } from "../lib/validation";
import { hasPinStore, PIN_MIN_LENGTH, pinWaitMs, setPin, verifyPin } from "../security/crypto";

/** Set, change or remove the PIN. Changing and removing ask for the current one. */
export function PinSettings() {
  const { t } = useTranslation();
  const { notify } = useToast();
  const hasPin = useStore(hasPinStore);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<{ current?: string; next?: string; repeat?: string }>({});
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);

  async function apply(pin: string | null) {
    setBusy(true);
    setFailed(false);
    try {
      if (hasPin && !(await verifyPin(asciiDigits(current)))) {
        const wait = Math.ceil((await pinWaitMs()) / 1000);
        setError({ current: wait ? t("lock.wait", { seconds: wait }) : t("lock.wrongPin") });
        return;
      }
      await setPin(pin);
      announceAuthChange(); // other tabs still hold the old data key
      setError({});
      setCurrent("");
      setNext("");
      setRepeat("");
      notify(t(pin === null ? "pin.removed" : "pin.saved"));
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    const pin = asciiDigits(next);
    if (!/^\d+$/.test(pin) || pin.length < PIN_MIN_LENGTH) {
      setError({ next: t("pin.tooShort", { min: PIN_MIN_LENGTH }) });
    } else if (pin !== asciiDigits(repeat)) setError({ repeat: t("pin.mismatch") });
    else void apply(pin);
  }

  const pinInput = { type: "password", inputMode: "numeric", autoComplete: "off" } as const;
  return (
    <form noValidate onSubmit={submit} className="flex max-w-md flex-col gap-4">
      <p className="text-muted">{t("pin.about", { minutes: 10 })}</p>
      {failed && <Alert>{t("errors.storage")}</Alert>}
      {hasPin && (
        <TextField
          label={t("pin.current")}
          {...pinInput}
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
          error={error.current}
        />
      )}
      <TextField
        label={t("pin.new")}
        hint={t("pin.hint", { min: PIN_MIN_LENGTH })}
        {...pinInput}
        value={next}
        onChange={(e) => setNext(e.target.value)}
        error={error.next}
      />
      <TextField
        label={t("pin.repeat")}
        {...pinInput}
        value={repeat}
        onChange={(e) => setRepeat(e.target.value)}
        error={error.repeat}
      />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" loading={busy}>
          {t(hasPin ? "pin.change" : "pin.set")}
        </Button>
        {hasPin && (
          <Button variant="secondary" disabled={busy} onClick={() => void apply(null)}>
            {t("pin.remove")}
          </Button>
        )}
      </div>
    </form>
  );
}
