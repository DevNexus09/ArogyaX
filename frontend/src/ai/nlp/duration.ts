/**
 * How long has it lasted? Twin of ml/src/arogya_ml/nlp/duration.py.
 * The words are data: content/nlp/duration.json.
 */
import data from "../../../../content/nlp/duration.json";
import { findAt, lexicon, tokenize, wordSet, type Span } from "./tokens";

export interface Duration {
  days: number | null;
  /** The patient gave a duration without a number: "onek din". */
  vague: boolean;
  span: Span | null;
}

interface Amount {
  /** null for "koyek". */
  value: number | null;
  unit: string;
  end: number;
}

const numbers = lexicon<number | null>([
  [null, data.vague_numbers],
  ...Object.entries(data.numbers).map(([n, words]) => [Number(n), words] as const),
]);
const units = lexicon(data.units.map((u) => [u.days, u.words] as const));
const phrases = lexicon(data.phrases.map((p) => [p.days, p.words] as const));
// "tindin", "অনেকদিন"
const joined = new Map(
  [...numbers]
    .filter(([number]) => !number.includes(" ") && number !== "a" && number !== "an")
    .flatMap(([number, value]) =>
      [...units.keys()].map((unit) => [number + unit, { value, unit }] as const),
    ),
);
const range = wordSet(data.range_words);
const notAfter = wordSet(data.not_after);
const notBefore = wordSet(data.not_before);
const ownerUnits = wordSet(data.owner_units);
const owners = wordSet(data.owners);
const since = wordSet(data.since_words);

/** The value and how many tokens it takes. */
function numberAt(words: string[], at: number): { value: number | null; size: number } | null {
  const word = words[at] ?? "";
  if (/^[0-9]+(\.[0-9]+)?$/.test(word)) return { value: Number(word), size: 1 };
  const size = findAt(words, at, numbers);
  if (size === 0) return null;
  return { value: numbers.get(words.slice(at, at + size).join(" ")) ?? null, size };
}

/** A number with its unit: "3 din", "3din", "tindin", "2-3 din", "2 or 3 days". */
function amountAt(words: string[], at: number): Amount | null {
  const one = joined.get(words[at]!);
  if (one) return { ...one, end: at + 1 };
  const [, digits, unit = ""] = /^([0-9]+(?:\.[0-9]+)?)(.*)$/.exec(words[at]!) ?? [];
  if (units.has(unit)) return { value: Number(digits), unit, end: at + 1 };
  const first = numberAt(words, at);
  if (!first) return null;
  let end = at + first.size;
  if (units.has(words[end] ?? "")) return { value: first.value, unit: words[end]!, end: end + 1 };
  if (range.has(words[end] ?? "")) end++;
  // A range counts as its longer end.
  const second = numberAt(words, end);
  if (!second || first.value === null || second.value === null) return null;
  if (second.value <= first.value) return null;
  end += second.size;
  if (!units.has(words[end] ?? "")) return null;
  return { value: second.value, unit: words[end]!, end: end + 1 };
}

/** Not an age ("45 bochor"), a rate ("3 times a day") or a later time ("2 din por"). */
function isDuration(words: string[], start: number, { unit, end }: Amount): boolean {
  const before = words[start - 1] ?? "";
  const after = words[end] ?? "";
  if (notAfter.has(before) || notBefore.has(after)) return false;
  const genitive = after === "er" || after === "এর";
  const owner = genitive ? (words[end + 1] ?? "") : after;
  if ((genitive || ownerUnits.has(unit)) && owners.has(owner)) return false;
  // "amar meye 6 bochor" is an age; "5 bochor dhore" is not.
  return units.get(unit)! < 365 || since.has(before) || since.has(after);
}

/** The first duration in a text. The span is a position in this text. */
export function parseDuration(text: string): Duration {
  const tokens = tokenize(text);
  const words = tokens.map((t) => t.text);
  for (let at = 0; at < words.length; at++) {
    let days: number | null = null;
    let end = at + findAt(words, at, phrases);
    if (end > at) {
      days = phrases.get(words.slice(at, end).join(" ")) ?? null;
    } else {
      const amount = amountAt(words, at);
      if (!amount || !isDuration(words, at, amount)) continue;
      end = amount.end;
      if (amount.value !== null) {
        days = Math.floor(amount.value * units.get(amount.unit)! * 100 + 0.5) / 100;
      }
    }
    return { days, vague: days === null, span: [tokens[at]!.start, tokens[end - 1]!.end] };
  }
  return { days: null, vague: false, span: null };
}
