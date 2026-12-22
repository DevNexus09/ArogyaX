import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { useAuth } from "../auth/useAuth";
import { Page } from "../components/Page";
import { Button, Card } from "../components/ui";
import { installPromptStore, isInstalled, isIos } from "../lib/install";
import { useStore } from "../lib/store";

function Install() {
  const { t } = useTranslation();
  const prompt = useStore(installPromptStore);
  if (isInstalled()) return <p>{t("install.done")}</p>;
  if (prompt) {
    return (
      <Button
        onClick={() => {
          installPromptStore.set(null); // the browser lets each prompt be used once
          void prompt.prompt();
        }}
      >
        {t("install.button")}
      </Button>
    );
  }
  return <p className="text-muted">{t(isIos() ? "install.ios" : "install.menu")}</p>;
}

export function MorePage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const links = [
    ["/profile", "profile.title"],
    ["/settings", "settings.title"],
    ["/conflicts", "conflicts.title"],
    ["/more/sync", "diagnostics.title"],
    ...(user?.role === "admin" || user?.role === "reviewer" ? [["/admin", "admin.title"]] : []),
  ] as [string, string][];
  return (
    <Page title={t("nav.more")}>
      {user && (
        <ul className="divide-y divide-line overflow-hidden rounded-card border border-line bg-raised">
          {links.map(([to, key]) => (
            <li key={to}>
              <Link to={to} className="flex min-h-touch items-center px-4 py-3 hover:bg-brand-soft">
                {t(key)}
              </Link>
            </li>
          ))}
        </ul>
      )}
      <Card title={t("install.title")}>
        <Install />
      </Card>
    </Page>
  );
}
