/**
 * How bad and how often? Twin of ml/src/arogya_ml/nlp/degrees.py.
 * The words are data: content/nlp/severity.json and content/nlp/frequency.json.
 */
import frequencyData from "../../../../content/nlp/frequency.json";
import severityData from "../../../../content/nlp/severity.json";
import { findAll, lexicon, tokenize, tokenRange, type Span } from "./tokens";

export type Severity = "mild" | "moderate" | "severe";
export type Frequency = "rare" | "sometimes" | "often" | "constant";

const order: Severity[] = ["mild", "moderate", "severe"];
const severityWords = lexicon<Severity | null>([
  ...order.map((level) => [level, severityData.levels[level]] as const),
  [null, severityData.ignore],
]);
const breaks = new Set(severityData.breaks);
const { rare, sometimes, often, constant } = frequencyData.levels;
const frequencyWords = lexicon<Frequency>([
  ["rare", rare],
  ["sometimes", sometimes],
  ["often", often],
  ["constant", constant],
]);

/** The nearest severity word around the entity, or the strongest one if no entity is given. */
export function parseSeverity(text: string, entitySpan?: Span): Severity | null {
  const tokens = tokenize(text);
  const words = tokens.map((t) => t.text);
  const found = findAll(words, severityWords);
  if (!entitySpan) return order.findLast((level) => found.some((f) => f.value === level)) ?? null;
  const entity = tokenRange(tokens, entitySpan);
  if (!entity) return null;
  let best: { distance: number; value: Severity } | null = null;
  for (const { start, end, value } of found) {
    if (!value) continue;
    const after = start >= entity[1];
    const between = after ? words.slice(entity[1], start) : words.slice(end, entity[0]);
    if (between.length > severityData.window || between.some((w) => breaks.has(w))) continue;
    // On a tie the word in front wins: "khub matha betha".
    if (!best || between.length < best.distance) best = { distance: between.length, value };
  }
  return best?.value ?? null;
}

/** The first frequency word in a text. */
export function parseFrequency(text: string): Frequency | null {
  const words = tokenize(text).map((t) => t.text);
  return findAll(words, frequencyWords)[0]?.value ?? null;
}
