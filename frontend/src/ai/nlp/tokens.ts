/**
 * Tokens and phrase lookup for the rule extractors. Twin of ml/src/arogya_ml/nlp/tokens.py.
 * The rules read the original text, not the normalized one: normalize() drops the commas and
 * dandas that end a clause.
 */
import { normalize } from "./normalize";

/** [start, end) as positions in a JS string. */
export type Span = [start: number, end: number];

export interface Token {
  /** A normalized word, or one punctuation mark. */
  text: string;
  start: number;
  end: number;
}

/** Phrases to values. The key is the phrase's token texts with a space between them. */
export type Lexicon<V> = Map<string, V>;

export interface Found<V> {
  start: number;
  end: number;
  value: V;
}

/** Words and punctuation marks, with their positions in the original text. */
export function tokenize(original: string): Token[] {
  const { text, offsets } = normalize(original);
  const tokens: Token[] = [];
  const addMarks = (start: number, end: number) => {
    for (let i = start; i < end; i++) {
      const mark = original[i]!;
      if (",;.!?\u0964\u0965\n".includes(mark)) {
        tokens.push({ text: mark === "\n" ? "." : mark, start: i, end: i + 1 });
      }
    }
  };
  let at = 0;
  for (const word of text.matchAll(/[^ ?]+/g)) {
    const start = offsets[word.index]!;
    addMarks(at, start);
    // normalize() cuts "khubbb" to "khub": the word still ends where its letters end.
    at = offsets[word.index + word[0].length - 1]! + 1;
    while (/^[a-zA-Z0-9\u0980-\u09ff]$/.test(original[at] ?? "")) at++;
    tokens.push({ text: word[0], start, end: at });
  }
  addMarks(at, original.length);
  return tokens;
}

function wordsOf(phrase: string): string {
  return tokenize(phrase)
    .map((t) => t.text)
    .join(" ");
}

export function lexicon<V>(groups: Iterable<readonly [V, readonly string[]]>): Lexicon<V> {
  const found: Lexicon<V> = new Map();
  for (const [value, phrases] of groups) {
    for (const phrase of phrases) found.set(wordsOf(phrase), value);
  }
  return found;
}

export function wordSet(words: readonly string[]): Set<string> {
  return new Set(words.map(wordsOf));
}

/** How many words the longest phrase that starts here has; 0 if there is none. */
export function findAt<V>(words: readonly string[], start: number, phrases: Lexicon<V>): number {
  // shortcut: no phrase has more than 5 words, raise it if one does (a Python test checks).
  for (let n = Math.min(5, words.length - start); n > 0; n--) {
    if (phrases.has(words.slice(start, start + n).join(" "))) return n;
  }
  return 0;
}

/** Every phrase from left to right, the longest first, without overlaps. */
export function findAll<V>(words: readonly string[], phrases: Lexicon<V>): Found<V>[] {
  const found: Found<V>[] = [];
  let at = 0;
  while (at < words.length) {
    const n = findAt(words, at, phrases);
    if (n > 0) {
      const value = phrases.get(words.slice(at, at + n).join(" ")) as V;
      found.push({ start: at, end: at + n, value });
    }
    at += n || 1;
  }
  return found;
}

/** The first token of a character span and the one after its last. */
export function tokenRange(tokens: readonly Token[], [start, end]: Span): Span | null {
  const first = tokens.findIndex((t) => t.start < end && t.end > start);
  const last = tokens.findLastIndex((t) => t.start < end && t.end > start);
  return first < 0 ? null : [first, last + 1];
}
