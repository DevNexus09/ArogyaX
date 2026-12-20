import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import bn from "./bn.json";
import en from "./en.json";

export const LANGUAGES = ["bn", "en"] as const;
export type Language = (typeof LANGUAGES)[number];

void i18n.use(initReactI18next).init({
  resources: { bn: { translation: bn }, en: { translation: en } },
  lng: "bn",
  fallbackLng: "bn",
  supportedLngs: LANGUAGES,
  interpolation: { escapeValue: false }, // React already escapes output
});

// Keep <html lang> in sync so screen readers pick the right voice.
const syncLang = (lng: string) => {
  document.documentElement.lang = lng;
};
syncLang(i18n.language);
i18n.on("languageChanged", syncLang);

export default i18n;
