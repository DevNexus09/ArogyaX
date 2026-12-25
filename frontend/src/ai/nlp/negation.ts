/**
 * Which entities does the patient deny? Twin of ml/src/arogya_ml/nlp/negation.py.
 * The cues are data: content/nlp/negation.json. When a sentence can be read both ways, the symptom
 * counts as present, because a missed red flag is worse than a false one.
 */
import data from "../../../../content/nlp/negation.json";
import { findAll, lexicon, tokenRange, wordSet, type Span, type Token } from "./tokens";

const cues = data.cues.map((cue) => ({ ...cue, between: wordSet(cue.between) }));
type Cue = (typeof cues)[number];
type Step = 1 | -1;

const phrases = lexicon<Cue | null>([
  [null, data.ignore],
  ...cues.map((cue) => [cue, cue.words] as const),
]);
const breaks = new Set(data.breaks);
const joins = new Set(data.joins);

/** One answer per span. tokens come from tokenize(), spans are positions in the same text. */
export function detectNegation(tokens: readonly Token[], entitySpans: readonly Span[]): boolean[] {
  const ranges = entitySpans.map((span) => tokenRange(tokens, span));
  const owner = new Map<number, number>();
  ranges.forEach((range, n) => {
    if (!range) return;
    for (let i = range[0]; i < range[1]; i++) if (!owner.has(i)) owner.set(i, n);
  });
  // A "na" inside a symptom ("ghum ashe na") denies nothing.
  const words = tokens.map((t, i) => (owner.has(i) ? "" : t.text));
  const denied = new Set<number>();

  /** The entity that a cue reaches when it looks from token `at` in one direction. */
  function reach(at: number, step: Step, cue: Cue): number | undefined {
    for (let n = 0; n <= cue.scope; n++, at += step) {
      if (owner.has(at)) return owner.get(at);
      if (!cue.between.has(words[at] ?? "")) return undefined;
    }
    return undefined;
  }

  /**
   * Carry the denial over "or" to the neighbours. In front of an English list, commas count too
   * if an "or" follows: "no fever, cough or vomiting".
   */
  function spread(entity: number, step: Step, cue: Cue): void {
    const waiting: number[] = [];
    for (;;) {
      const [start, end] = ranges[entity]!;
      let at = step > 0 ? end : start - 1;
      let joined = false;
      let comma = false;
      for (; at >= 0 && at < words.length && !owner.has(at); at += step) {
        const word = words[at]!;
        if (joins.has(word)) joined = true;
        else if (word === ",") comma = true;
        else if (!cue.between.has(word)) return;
      }
      const next = owner.get(at);
      if (next === undefined || !(joined || comma) || (comma && step < 0)) return;
      entity = next;
      waiting.push(entity);
      if (joined) waiting.forEach((n) => denied.add(n));
    }
  }

  const found = findAll(words, phrases);
  for (const { start, end, value } of found) {
    // No cue may pass these: "matha betha ar kono shomossha nai" keeps the headache.
    if (!value) words.fill("", start, end);
  }
  for (const { start, end, value: cue } of found) {
    if (!cue) continue;
    // "jor na kashi": fever or cough?
    if (["na", "না"].includes(words[start]!) && owner.has(end) && owner.has(start - 1)) continue;
    let step: Step = 1;
    let target = cue.position === "post" ? undefined : reach(end, 1, cue);
    const endsClause = end >= words.length || breaks.has(words[end]!);
    if (
      cue.position === "post" ||
      (cue.position === "both" && target === undefined && endsClause)
    ) {
      step = -1;
      target = reach(start - 1, -1, cue);
    }
    if (target !== undefined) {
      denied.add(target);
      spread(target, step, cue);
    }
  }
  // Overlapping spans share the answer of the one that owns the tokens.
  return ranges.map((range) => range !== null && denied.has(owner.get(range[0])!));
}
