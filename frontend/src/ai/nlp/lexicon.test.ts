import * as fc from "fast-check";
import { readFileSync } from "node:fs";
import { describe, expect, it, test } from "vitest";
import ontology from "../../../../content/ontology/symptoms.json";
import { edits, Lexicon, type Entity, type Match, type ModelSpan } from "./lexicon";
import { normalize } from "./normalize";

interface MatchCase {
  kind: "match";
  text: string;
  found: { text: string; code: string; score: number; variant: string }[];
}
interface ResolveCase {
  kind: "resolve";
  text: string;
  code: string | null;
}
interface MergeCase {
  kind: "merge";
  name: string;
  text: string;
  model: ModelSpan[];
  lexicon: Match[];
  merged: Entity[];
}
type Case = MatchCase | ResolveCase | MergeCase;

// The Python suite reads the same file.
const rows = readFileSync("../content/fixtures/nlp/lexicon.jsonl", "utf8")
  .trim()
  .split("\n")
  .map((line) => JSON.parse(line) as Case);
const lexicon = new Lexicon(ontology.items);

describe("match", () => {
  test.each(rows.filter((r) => r.kind === "match"))("$text", (c) => {
    const { text } = normalize(c.text);
    const found = lexicon.match(text).map(({ start, end, code, score, variant }) => ({
      text: text.slice(start, end),
      code,
      score: Math.round(score * 10000) / 10000,
      variant,
    }));
    expect(found).toEqual(c.found);
  });
});

describe("resolve", () => {
  test.each(rows.filter((r) => r.kind === "resolve"))("$text", ({ text, code }) => {
    expect(lexicon.resolve(normalize(text).text)).toBe(code);
  });
});

describe("mergeEntities", () => {
  test.each(rows.filter((r) => r.kind === "merge"))("$name", (c) => {
    expect(lexicon.mergeEntities(c.model, c.lexicon, c.text)).toEqual(c.merged);
  });
});

test.each([
  ["jor", "jor", 0],
  ["abcd", "abdc", 1],
  ["abcd", "acd", 1],
  ["abcd", "xbcde", 2],
  ["", "ab", 2],
])("edits(%s, %s) is %i", (a, b, n) => {
  expect(edits(a, b)).toBe(n);
  expect(edits(b, a)).toBe(n);
});

it("never throws", () => {
  fc.assert(
    fc.property(fc.string({ unit: "binary" }), (message) => {
      const { text } = normalize(message);
      for (const m of lexicon.match(text)) expect(text.slice(m.start, m.end).trim()).not.toBe("");
      lexicon.resolve(text);
    }),
  );
});

it("matches a 300-character text in under 10 ms", () => {
  const message =
    "amar khub buke bethaa ar shash koshto, hedache, jorr 3 din dhore, পাতলা পায়খানা ";
  const { text } = normalize(message.repeat(5).slice(0, 300));
  // Best of ten: a busy CI machine must not fail the test.
  const times = Array.from({ length: 10 }, () => {
    const start = performance.now();
    lexicon.match(text);
    return performance.now() - start;
  });
  expect(Math.min(...times)).toBeLessThan(10);
});
