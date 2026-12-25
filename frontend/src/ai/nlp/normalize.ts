/**
 * Text normalizer (design §6.1 step 2). Twin of ml/src/arogya_ml/nlp/normalize.py.
 * The rules are data: content/nlp/normalization.json. Change them there, for both languages at once.
 */
import data from "../../../../content/nlp/normalization.json";

export interface Normalized {
  text: string;
  /**
   * offsets[i] is where text[i] came from (a JS string index; Python counts an emoji as one).
   * The words text.slice(a, b) are original.slice(offsets[a], offsets[b]) when a space follows
   * them; for the last word, offsets[b] is undefined, which slices to the end.
   */
  offsets: number[];
}

const digits = new Map([...data.digits].map((digit, n) => [digit, String(n)]));
const rules = data.rules.map((r) => ({ ...r, from: new RegExp(r.from, "gu") }));
const variants = new Map(
  Object.entries(data.variants).flatMap(([kept, others]) => others.map((other) => [other, kept])),
);

function rewrite(
  { text, offsets }: Normalized,
  pattern: RegExp,
  replace: (match: RegExpMatchArray) => string,
): Normalized {
  let out = "";
  const moved: number[] = [];
  let last = 0;
  const copyUntil = (end: number) => {
    out += text.slice(last, end);
    for (; last < end; last++) moved.push(offsets[last]!);
  };
  for (const match of text.matchAll(pattern)) {
    const end = match.index + match[0].length;
    copyUntil(match.index);
    const replacement = replace(match);
    out += replacement;
    for (let i = 0; i < replacement.length; i++) {
      moved.push(offsets[Math.min(match.index + i, end - 1)]!);
    }
    last = end;
  }
  copyUntil(text.length);
  return { text: out, offsets: moved };
}

export function normalize(original: string): Normalized {
  let done: Normalized = { text: "", offsets: [] };
  let at = 0;
  for (const char of original) {
    for (const part of char.normalize("NFD").toLowerCase()) {
      const plain = digits.get(part) ?? part;
      done.text += plain;
      for (let i = 0; i < plain.length; i++) done.offsets.push(at);
    }
    at += char.length;
  }
  for (const { from, to, repeat } of rules) {
    done = rewrite(done, from, (match) => (match[1] ?? "").repeat(repeat) + to);
  }
  return rewrite(done, /[^ ]+/gu, ([word]) => variants.get(word) ?? word);
}
