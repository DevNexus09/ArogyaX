/**
 * Finds symptoms by their known wordings (design §6.1 step 5). Twin of
 * ml/src/arogya_ml/nlp/lexicon.py.
 * The wordings come from the ontology; the limits and the stop list are content/nlp/lexicon.json.
 */
import config from "../../../../content/nlp/lexicon.json";
import { normalize } from "./normalize";

/** What the matcher needs of an ontology item. */
export interface SymptomWordings {
  code: string;
  label_en: string;
  label_bn: string;
  en_variants: readonly string[];
  bn_variants: readonly string[];
  banglish_variants: readonly string[];
}

export interface Match {
  start: number;
  end: number;
  code: string;
  score: number;
  variant: string;
}

export interface ModelSpan {
  start: number;
  end: number;
  prob: number;
  code: string | null;
}

export interface Entity {
  start: number;
  end: number;
  /** null: no known symptom is close enough, so the dialogue has to ask. */
  code: string | null;
  prob: number;
  source: "model" | "lexicon" | "both";
}

interface Node {
  next: Map<string, Node>;
  /** Set if a wording ends here. */
  end?: { variant: string; code: string };
}

const notFuzzy = new Set(config.not_fuzzy.map((word) => normalize(word).text));
const latin = /^[a-z']+$/;
const bangla = /^[\u0980-\u09ff\u200d]+$/;
const skeleton = (word: string) => word.replace(/[\u09be-\u09cc\u09d7]/g, "");

/** Damerau-Levenshtein distance: a swap of two neighbours is one edit. */
export function edits(a: string, b: string): number {
  let last: number[] = [];
  let before: number[] = [];
  let row = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    [last, before, row] = [before, row, [i]];
    for (let j = 1; j <= b.length; j++) {
      const change = a[i - 1] === b[j - 1] ? 0 : 1;
      let cost = Math.min(before[j]! + 1, row[j - 1]! + 1, before[j - 1]! + change);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        cost = Math.min(cost, last[j - 2]! + 1);
      }
      row.push(cost);
    }
  }
  return row[b.length]!;
}

const overlap = (a: ModelSpan, b: Match) => Math.min(a.end, b.end) - Math.max(a.start, b.start);

/** The first item for which no other is better. */
function best<T>(items: readonly T[], better: (a: T, b: T) => number): T | undefined {
  return items.reduce<T | undefined>(
    (top, item) => (top === undefined || better(item, top) > 0 ? item : top),
    undefined,
  );
}

export class Lexicon {
  private readonly root: Node = { next: new Map() };
  private readonly variants = new Map<string, string>();
  private readonly vocabulary: Set<string>;
  private readonly latinWords: string[];
  private readonly skeletons = new Map<string, string[]>();

  constructor(symptoms: Iterable<SymptomWordings>) {
    for (const s of symptoms) {
      const wordings = [s.label_en, s.label_bn];
      for (const wording of wordings.concat(s.en_variants, s.bn_variants, s.banglish_variants)) {
        const variant = normalize(wording).text;
        if (!this.variants.has(variant)) this.variants.set(variant, s.code);
        let node = this.root;
        for (const word of variant.split(" ")) {
          let child = node.next.get(word);
          if (!child) node.next.set(word, (child = { next: new Map() }));
          node = child;
        }
        node.end ??= { variant, code: s.code };
      }
    }
    this.vocabulary = new Set([...this.variants.keys()].flatMap((v) => v.split(" ")));
    this.latinWords = [...this.vocabulary].filter((word) => latin.test(word));
    for (const word of this.vocabulary) {
      if (!bangla.test(word)) continue;
      const key = skeleton(word);
      this.skeletons.set(key, [...(this.skeletons.get(key) ?? []), word]);
    }
  }

  /** The ontology words that this word may be a misspelling of, with the edits. */
  private similar(word: string): Map<string, number> {
    if (bangla.test(word)) {
      const known = this.skeletons.get(skeleton(word)) ?? [];
      return new Map(known.map((other) => [other, edits(word, other)]));
    }
    if (this.vocabulary.has(word) || notFuzzy.has(word)) return new Map([[word, 0]]);
    const found = new Map<string, number>();
    if (word.length < 4 || !latin.test(word)) return found;
    for (const other of this.latinWords) {
      const shorter = Math.min(word.length, other.length);
      const limit = shorter < 4 ? 0 : shorter < 8 ? 1 : 2;
      if (Math.abs(word.length - other.length) > limit) continue;
      const n = edits(word, other);
      if (n <= limit) found.set(other, n);
    }
    return found;
  }

  /**
   * Known wordings in a normalized text, misspelled ones too, without overlaps. A longer wording
   * beats a shorter one; between equals the better spelled one wins.
   */
  match(text: string): Match[] {
    const words = [...text.matchAll(/[^ ]+/g)].map((m) => ({ text: m[0], start: m.index }));
    const similar = words.map((w) => this.similar(w.text));
    const candidates: { from: number; to: number; match: Match }[] = [];

    const walk = (node: Node, from: number, to: number, wrong: number) => {
      if (node.end) {
        const score = 1 - wrong / node.end.variant.length;
        if (score >= config.min_score) {
          const last = words[to - 1]!;
          const span = { start: words[from]!.start, end: last.start + last.text.length };
          candidates.push({ from, to, match: { ...span, ...node.end, score } });
        }
      }
      if (to === words.length) return;
      for (const [word, more] of similar[to]!) {
        const child = node.next.get(word);
        if (child) walk(child, from, to + 1, wrong + more);
      }
      // One word written as two: the space is one edit.
      const child = to + 1 < words.length && node.next.get(words[to]!.text + words[to + 1]!.text);
      if (child) walk(child, from, to + 2, wrong + 1);
    };
    words.forEach((_, i) => walk(this.root, i, i, 0));

    candidates.sort(
      (a, b) => b.to - b.from - (a.to - a.from) || b.match.score - a.match.score || a.from - b.from,
    );
    const taken = words.map(() => false);
    const found: Match[] = [];
    for (const { from, to, match } of candidates) {
      if (taken.slice(from, to).includes(true)) continue;
      taken.fill(true, from, to);
      found.push(match);
    }
    return found.sort((a, b) => a.start - b.start);
  }

  /** The code for the normalized text of one symptom span. */
  resolve(spanText: string): string | null {
    const size = (m: Match) => m.variant.split(" ").length;
    const found = best(this.match(spanText), (a, b) => size(a) - size(b) || a.score - b.score);
    if (found) return found.code;
    let top = config.resolve;
    let code: string | null = null;
    for (const [variant, itsCode] of this.variants) {
      const longest = Math.max(variant.length, spanText.length);
      if (Math.min(variant.length, spanText.length) / longest <= top) continue;
      const score = 1 - edits(spanText, variant) / longest;
      if (score > top) [top, code] = [score, itsCode];
    }
    return code;
  }

  /** One list of symptoms from both sources. All positions are in this normalized text. */
  mergeEntities(
    modelSpans: readonly ModelSpan[],
    lexiconSpans: readonly Match[],
    text: string,
  ): Entity[] {
    const merged: Entity[] = [];
    const used = new Set<Match>();
    for (const span of modelSpans) {
      const { start, end, prob } = span;
      const known = lexiconSpans.filter((m) => overlap(span, m) > 0);
      const sure = known.filter((m) => m.score >= config.lexicon_only);
      if (prob < config.model_only && sure.length === 0) continue;
      if (new Set(sure.map((m) => m.code)).size > 1) {
        // One span over two symptoms: keep both, one of them may be a red flag.
        for (const m of sure) {
          if (used.has(m)) continue;
          used.add(m);
          const { start, end, code } = m;
          merged.push({ start, end, code, prob: Math.max(prob, m.score), source: "both" });
        }
        continue;
      }
      const code = prob >= config.model_only ? span.code : null;
      const nearest = best(
        known,
        (a, b) => overlap(span, a) - overlap(span, b) || a.score - b.score,
      );
      if (nearest) {
        known.forEach((m) => used.add(m));
        const both = { prob: Math.max(prob, nearest.score), source: "both" } as const;
        merged.push({ start, end, code: code ?? nearest.code, ...both });
      } else {
        const found = code ?? this.resolve(text.slice(start, end));
        merged.push({ start, end, code: found, prob, source: "model" });
      }
    }
    for (const m of lexiconSpans) {
      if (used.has(m) || m.score < config.lexicon_only) continue;
      merged.push({ start: m.start, end: m.end, code: m.code, prob: m.score, source: "lexicon" });
    }
    return merged.sort((a, b) => a.start - b.start || a.end - b.end);
  }
}
