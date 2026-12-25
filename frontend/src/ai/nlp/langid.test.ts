import { readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { identify, type Lang } from "./langid";
import { normalize } from "./normalize";

interface Case {
  input: string;
  lang: Lang;
  confidence: number;
}

// The Python suite reads the same file.
const cases = readFileSync("../content/fixtures/nlp/langid.jsonl", "utf8")
  .trim()
  .split("\n")
  .map((line) => JSON.parse(line) as Case);

test.each(cases)("$lang: $input", ({ input, lang, confidence }) => {
  const result = identify(normalize(input).text);
  expect(result.lang).toBe(lang);
  expect(result.confidence).toBeCloseTo(confidence, 6);
});

test.each([
  [86, 14, "bn"],
  [85, 15, "mixed"],
  [60, 40, "mixed"],
  [15, 85, "mixed"],
])("%i Bengali and %i Latin letters: %s", (bengali, latin, lang) => {
  const text = `${"ক".repeat(bengali)} ${"a".repeat(latin)}`;
  expect(identify(text)).toEqual({ lang, confidence: 1 });
});

test("a little Bengali goes to the classifier", () => {
  expect(["en", "banglish"]).toContain(identify(`${"ক".repeat(14)} ${"a".repeat(86)}`).lang);
});
