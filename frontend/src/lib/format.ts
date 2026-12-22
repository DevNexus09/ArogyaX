const LOCALES: Record<string, string> = { bn: "bn-BD", en: "en-GB" };

/** Timestamps are stored in UTC and always shown in Asia/Dhaka (Global Constraints). */
export function formatDateTime(iso: string | number, lang: string): string {
  return new Intl.DateTimeFormat(LOCALES[lang] ?? "en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Dhaka",
  }).format(new Date(iso));
}

export function formatNumber(value: number, lang: string): string {
  return new Intl.NumberFormat(LOCALES[lang] ?? "en-GB", { maximumFractionDigits: 1 }).format(
    value,
  );
}

export function formatBytes(bytes: number, lang: string): string {
  return `${formatNumber(bytes / (1024 * 1024), lang)} MB`;
}
