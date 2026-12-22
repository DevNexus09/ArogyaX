import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { Page } from "../components/Page";
import { buttonClass, EmptyState } from "../components/ui";

/** Modules that arrive in later phases. */
export function PlaceholderPage({ nameKey }: { nameKey: string }) {
  const { t } = useTranslation();
  return (
    <Page title={t(nameKey)}>
      <EmptyState title={t("placeholder.title")} description={t("placeholder.text")} />
    </Page>
  );
}

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <Page title={t("notFound.title")}>
      <Link to="/" className={buttonClass("secondary", "self-start")}>
        {t("notFound.home")}
      </Link>
    </Page>
  );
}
