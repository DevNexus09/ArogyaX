import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { Page } from "../components/Page";
import { Button, buttonClass, Card, Spinner } from "../components/ui";
import { useProfile } from "../sync/hooks";
import { localWrite } from "../sync/repository";
import { ConsentList } from "./ConsentList";
import { ProfileForm } from "./ProfileForm";

export function OnboardingPage() {
  const { t } = useTranslation();
  const profile = useProfile();
  const [step, setStep] = useState<"profile" | "consents" | "done">("profile");
  if (profile === undefined) return <Spinner label={t("common.loading")} />;

  const number = { profile: 1, consents: 2, done: 3 }[step];
  return (
    <Page title={t(`onboarding.${step}`)}>
      <p className="text-muted">{t("onboarding.step", { number, total: 3 })}</p>
      {step === "profile" && (
        <>
          <p>{t("onboarding.profileText")}</p>
          <ProfileForm
            initial={profile}
            submitLabel={t("common.next")}
            onSubmit={async (fields) => {
              await localWrite(
                "patient_profiles",
                { id: profile?.id, ...fields },
                profile ? { seen: profile } : {},
              );
              setStep("consents");
            }}
          />
        </>
      )}
      {step === "consents" && (
        <Card>
          <p className="mb-3">{t("onboarding.consentsText")}</p>
          <ConsentList />
          <Button className="mt-4" onClick={() => setStep("done")}>
            {t("common.next")}
          </Button>
        </Card>
      )}
      {step === "done" && (
        <Card>
          <p className="mb-4">{t("onboarding.doneText")}</p>
          <div className="flex flex-wrap gap-3">
            <Link to="/" className={buttonClass()}>
              {t("nav.home")}
            </Link>
            <Link to="/profile" className={buttonClass("secondary")}>
              {t("profile.title")}
            </Link>
          </div>
        </Card>
      )}
    </Page>
  );
}
