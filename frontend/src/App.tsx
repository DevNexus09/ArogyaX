import { useTranslation } from "react-i18next";
import { Route, Routes } from "react-router";

function LanguageSwitch() {
  const { t, i18n } = useTranslation();
  const next = i18n.language === "bn" ? "en" : "bn";
  return (
    <button
      type="button"
      onClick={() => void i18n.changeLanguage(next)}
      className="rounded-md border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-600"
    >
      {t("app.switchLanguage")}
    </button>
  );
}

function HomePage() {
  const { t } = useTranslation();
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col items-center justify-center gap-4 p-6">
      <h1 className="text-3xl font-semibold text-emerald-700">{t("app.name")}</h1>
      <p className="text-slate-600">{t("home.title")}</p>
      <LanguageSwitch />
    </main>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
    </Routes>
  );
}
