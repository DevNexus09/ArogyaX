/**
 * Language identifier (design §6.1 step 3). Twin of ml/src/arogya_ml/nlp/langid.py.
 * Script shares decide bn and mixed; a character n-gram model decides en or banglish.
 * The weights come from `arogya-ml nlp train-langid`.
 */
import model from "../../../../content/nlp/langid_weights.json";

export type Lang = "bn" | "en" | "banglish" | "mixed";

export interface LangId {
  lang: Lang;
  /** 1 when the script decided; 0 when there is no letter to go on (then lang means nothing). */
  confidence: number;
}

const MIXED_SHARE = 0.15;
const weights = new Map(Object.entries(model.weights).map(([b, weight]) => [Number(b), weight]));
const utf8 = new TextEncoder();

/** The distinct 1-4-gram buckets (FNV-1a 32-bit over UTF-8), in order of first appearance. */
function buckets(text: string): Set<number> {
  const chars = Array.from(` ${text} `, (char) => utf8.encode(char));
  const found = new Set<number>();
  for (let start = 0; start < chars.length; start++) {
    let value = 0x811c9dc5;
    for (const char of chars.slice(start, start + 4)) {
      for (const byte of char) value = Math.imul(value ^ byte, 0x01000193);
      found.add((value >>> 0) % model.buckets);
    }
  }
  return found;
}

/** The language of a text that went through normalize(). */
export function identify(text: string): LangId {
  const bengali = text.match(/[\u0980-\u09ff]/g)?.length ?? 0;
  const latin = text.match(/[a-z]/g)?.length ?? 0;
  const letters = bengali + latin;
  if (letters === 0) return { lang: "en", confidence: 0 };
  if (latin / letters < MIXED_SHARE) return { lang: "bn", confidence: 1 };
  if (bengali / letters >= MIXED_SHARE) return { lang: "mixed", confidence: 1 };
  const found = buckets(text);
  let total = 0;
  for (const bucket of found) total += weights.get(bucket) ?? 0;
  const banglish = 1 / (1 + Math.exp(-(model.bias + total / Math.sqrt(found.size))));
  return banglish >= model.threshold
    ? { lang: "banglish", confidence: banglish }
    : { lang: "en", confidence: 1 - banglish };
}
