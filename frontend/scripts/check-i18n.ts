// Fails (exit 1) when bn.json and en.json don't have the same keys. Run: pnpm i18n:check
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

type Messages = { [key: string]: string | Messages };

export function flattenKeys(obj: Messages, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([key, value]) => {
    const path = prefix ? `${prefix}.${key}` : key;
    return typeof value === "string" ? [path] : flattenKeys(value, path);
  });
}

export function diffKeys(bn: Messages, en: Messages) {
  const bnKeys = new Set(flattenKeys(bn));
  const enKeys = new Set(flattenKeys(en));
  return {
    missingInBn: [...enKeys].filter((k) => !bnKeys.has(k)).sort(),
    missingInEn: [...bnKeys].filter((k) => !enKeys.has(k)).sort(),
  };
}

function main(argv: string[]): number {
  const here = (p: string) => fileURLToPath(new URL(p, import.meta.url));
  const [bnPath = here("../src/i18n/bn.json"), enPath = here("../src/i18n/en.json")] = argv;
  const read = (p: string) => JSON.parse(readFileSync(p, "utf8")) as Messages;
  const { missingInBn, missingInEn } = diffKeys(read(bnPath), read(enPath));
  if (missingInBn.length === 0 && missingInEn.length === 0) {
    console.log("i18n:check OK — bn and en have the same keys");
    return 0;
  }
  if (missingInBn.length) console.error(`Missing in bn.json: ${missingInBn.join(", ")}`);
  if (missingInEn.length) console.error(`Missing in en.json: ${missingInEn.join(", ")}`);
  return 1;
}

// Run only as a CLI, not when imported by the tests.
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  process.exit(main(process.argv.slice(2)));
}
