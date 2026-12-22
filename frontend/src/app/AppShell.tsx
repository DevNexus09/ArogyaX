import { clsx } from "clsx";
import { useTranslation } from "react-i18next";
import { Link, NavLink, Outlet } from "react-router";

import logo from "../assets/logo.svg";
import { useAuth } from "../auth/useAuth";
import { SyncBadge } from "../components/SyncBadge";
import { Badge } from "../components/ui";
import { setLanguage } from "../i18n";
import { useOnlineStatus } from "../lib/network";

const NAV = [
  { to: "/", key: "home", icon: "⌂" },
  { to: "/assistant", key: "assistant", icon: "✚" },
  { to: "/appointments", key: "appointments", icon: "◷" },
  { to: "/records", key: "records", icon: "☰" },
  { to: "/more", key: "more", icon: "⋯" },
] as const;

/** One <nav>: a bottom bar on phones, a side rail from the md breakpoint. */
function MainNav() {
  const { t } = useTranslation();
  return (
    <nav
      aria-label={t("nav.label")}
      className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-raised md:static md:w-52 md:shrink-0 md:border-t-0 md:bg-transparent"
    >
      <ul className="flex justify-around md:sticky md:top-20 md:flex-col md:gap-1 md:p-3">
        {NAV.map(({ to, key, icon }) => (
          <li key={to} className="flex-1">
            <NavLink
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                clsx(
                  "flex min-h-14 flex-col items-center justify-center gap-0.5 px-1 text-center text-xs md:min-h-touch md:flex-row md:justify-start md:gap-3 md:rounded-control md:px-3 md:text-base",
                  isActive
                    ? "font-semibold text-brand md:bg-brand-soft"
                    : "text-muted hover:text-ink",
                )
              }
            >
              <span aria-hidden="true" className="text-lg leading-none">
                {icon}
              </span>
              {t(`nav.${key}`)}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function TopBar() {
  const { t, i18n } = useTranslation();
  const online = useOnlineStatus();
  const { user } = useAuth();
  const other = i18n.language === "bn" ? "en" : "bn";
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-raised">
      <div className="mx-auto flex min-h-14 max-w-5xl items-center gap-2 px-4">
        <Link to="/" className="mr-auto flex min-h-touch items-center gap-2 font-semibold">
          <img src={logo} alt="" className="size-8" />
          <span className="hidden sm:inline">{t("app.name")}</span>
          <span className="sr-only sm:hidden">{t("app.name")}</span>
        </Link>
        <span role="status">
          <Badge tone={online ? "success" : "warning"}>
            {t(online ? "network.online" : "network.offline")}
          </Badge>
        </span>
        {user && <SyncBadge />}
        <button
          type="button"
          lang={other}
          onClick={() => setLanguage(other)}
          className="min-h-touch rounded-control border border-field px-3 text-sm hover:bg-brand-soft"
        >
          {t("app.switchLanguage")}
        </button>
      </div>
    </header>
  );
}

export function AppShell() {
  const { t } = useTranslation();
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-control focus:bg-brand focus:px-4 focus:py-2 focus:text-on-brand"
      >
        {t("app.skipToContent")}
      </a>
      <TopBar />
      <div className="mx-auto flex w-full max-w-5xl flex-1 md:flex-row">
        <MainNav />
        <main id="main" tabIndex={-1} className="min-w-0 flex-1 p-4 pb-24 outline-none md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
