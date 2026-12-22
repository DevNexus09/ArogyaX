import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { useAuth } from "../auth/useAuth";
import { buttonClass, Card } from "../components/ui";
import { useProfile } from "../sync/hooks";

function Welcome() {
  const { t } = useTranslation();
  const profile = useProfile();
  return (
    <>
      <p className="text-lg">
        {profile?.full_name ? t("home.hello", { name: profile.full_name }) : t("home.title")}
      </p>
      {profile === null && (
        <Card title={t("home.finishProfile")}>
          <p className="mb-3 text-muted">{t("home.finishProfileText")}</p>
          <Link to="/onboarding" className={buttonClass()}>
            {t("home.finishProfile")}
          </Link>
        </Card>
      )}
      <Card title={t("notes.title")}>
        <p className="mb-3 text-muted">{t("notes.intro")}</p>
        <Link to="/records/notes" className={buttonClass("secondary")}>
          {t("notes.open")}
        </Link>
      </Card>
    </>
  );
}

export function HomePage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  return (
    <div className="flex flex-col gap-5">
      <title>{t("app.name")}</title>
      <h1 className="text-3xl font-semibold text-brand">{t("app.name")}</h1>
      {user ? (
        <Welcome />
      ) : (
        <>
          <p className="max-w-prose text-lg">{t("home.tagline")}</p>
          <div className="flex flex-wrap gap-3">
            <Link to="/register" className={buttonClass()}>
              {t("auth.register")}
            </Link>
            <Link to="/login" className={buttonClass("secondary")}>
              {t("auth.login")}
            </Link>
          </div>
        </>
      )}
    </div>
  );
}
