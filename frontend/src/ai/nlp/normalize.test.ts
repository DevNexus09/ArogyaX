import * as fc from "fast-check";
import { readFileSync } from "node:fs";
import { expect, it, test } from "vitest";
import data from "../../../../content/nlp/normalization.json";
import { normalize } from "./normalize";

interface Case {
  name: string;
  input: string;
  text: string;
  offsets: number[];
}

// The Python suite reads the same file.
const cases = readFileSync("../content/fixtures/nlp/normalize.jsonl", "utf8")
  .trim()
  .split("\n")
  .map((line) => JSON.parse(line) as Case);

/** The file counts like Python, where an emoji is one; a JS string counts it as two. */
function jsOffsets({ input, offsets }: Case): number[] {
  const starts: number[] = [];
  let at = 0;
  for (const char of input) {
    starts.push(at);
    at += char.length;
  }
  return offsets.map((i) => starts[i] ?? NaN);
}

test.each(cases)("$name", (c) => {
  expect(normalize(c.input)).toEqual({ text: c.text, offsets: jsOffsets(c) });
});

// Plain random strings almost never build the sequences that the rules are about.
const tricky = [..."aAkrহরযজড়কািেোৌৗ়্ঁ০৩39\u200c\u200d\u200b'’.?,। \n😷é\u0301\ud83d"];
const pieces = fc.array(
  fc.constantFrom(...tricky, ...Object.entries(data.variants).flatMap(([k, v]) => [k, ...v])),
);

test.each([
  ["any text", fc.string({ unit: "binary" })],
  ["tricky pieces", pieces.map((p) => p.join(""))],
  ["tricky words", pieces.map((p) => p.join(" "))],
])("properties hold for %s", (_, messages) => {
  fc.assert(
    fc.property(messages, (message) => {
      const { text, offsets } = normalize(message);
      expect(offsets).toHaveLength(text.length);
      expect(offsets).toEqual([...offsets].sort((a, b) => a - b));
      expect(offsets.every((i) => i >= 0 && i < message.length)).toBe(true);
      expect(normalize(text).text).toBe(text);
      expect(text.normalize("NFC")).toBe(text);
    }),
    { numRuns: 500 },
  );
});

it("handles a 5,000-character paste in under 50 ms", () => {
  const paste = "Amar জ্বর ৩ din!!! 😷 proshabbb ".repeat(200).slice(0, 5000);
  normalize(paste);
  // Best of five: a busy CI machine must not fail the test.
  const times = Array.from({ length: 5 }, () => {
    const start = performance.now();
    normalize(paste);
    return performance.now() - start;
  });
  expect(Math.min(...times)).toBeLessThan(50);
});
