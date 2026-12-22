import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import bn from "./bn.json";
import en from "./en.json";

export const LANGUAGES = ["bn", "en"] as const;
export type Language = (typeof LANGUAGES)[number];

const STORED = "arogyax.lang";
const stored = localStorage.getItem(STORED);

void i18n.use(initReactI18next).init({
  resources: { bn: { translation: bn }, en: { translation: en } },
  lng: LANGUAGES.find((l) => l === stored) ?? "bn",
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

/** The user's choice, remembered on this device. */
export function setLanguage(lng: Language): void {
  localStorage.setItem(STORED, lng);
  void i18n.changeLanguage(lng);
}

export default i18n;
