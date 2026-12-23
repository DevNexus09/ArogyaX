import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { Page } from "../components/Page";
import { Badge, Card } from "../components/ui";

const SECTIONS = ["users", "doctors", "models", "llm", "facilities", "audit"] as const;

/** Placeholder: each phase turns its entry into a link. */
export function AdminPage() {
  const { t } = useTranslation();
  return (
    <Page title={t("admin.title")}>
      <Card>
        <ul className="divide-y divide-line">
          <li>
            <Link to="/admin/review" className="flex min-h-touch items-center py-2 text-brand">
              {t("admin.content")}
            </Link>
          </li>
          {SECTIONS.map((key) => (
            <li key={key} className="flex min-h-touch items-center justify-between gap-3 py-2">
              {t(`admin.${key}`)}
              <Badge>{t("admin.soon")}</Badge>
            </li>
          ))}
        </ul>
      </Card>
    </Page>
  );
}
