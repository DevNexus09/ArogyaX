import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { Page } from "../components/Page";
import { buttonClass, Card } from "../components/ui";

export function RecordsPage() {
  const { t } = useTranslation();
  return (
    <Page title={t("nav.records")}>
      <Card title={t("notes.title")}>
        <p className="mb-3 text-muted">{t("notes.intro")}</p>
        <Link to="/records/notes" className={buttonClass()}>
          {t("notes.open")}
        </Link>
      </Card>
      <Card title={t("profile.title")}>
        <Link to="/profile" className={buttonClass("secondary")}>
          {t("profile.open")}
        </Link>
      </Card>
    </Page>
  );
}
