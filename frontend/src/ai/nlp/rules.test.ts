import * as fc from "fast-check";
import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { parseFrequency, parseSeverity } from "./degrees";
import { parseDuration } from "./duration";
import { detectNegation } from "./negation";
import { tokenize, type Span } from "./tokens";

// The Python suite reads the same files.
function cases<T>(name: string): T[] {
  return readFileSync(`../content/fixtures/nlp/${name}.jsonl`, "utf8")
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line) as T);
}

/** Where the entities stand, in the order they are given. */
function spans(text: string, entities: string[]): Span[] {
  let at = 0;
  return entities.map((entity) => {
    const start = text.indexOf(entity, at);
    expect(start).toBeGreaterThanOrEqual(0);
    at = start + entity.length;
    return [start, at];
  });
}

test("tokens keep punctuation and original positions", () => {
  const text = "😷 Jorrrr nai, KASHI ৩.৫ din।";
  const tokens = tokenize(text);
  expect(tokens.map((t) => t.text)).toEqual(["jor", "nai", ",", "kashi", "3.5", "din", "।"]);
  expect(tokens.map((t) => text.slice(t.start, t.end))).toEqual([
    "Jorrrr",
    "nai",
    ",",
    "KASHI",
    "৩.৫",
    "din",
    "।",
  ]);
});

describe("negation", () => {
  test.each(cases<{ text: string; entities: { text: string; negated: boolean }[] }>("negation"))(
    "$text",
    ({ text, entities }) => {
      const at = spans(
        text,
        entities.map((e) => e.text),
      );
      expect(detectNegation(tokenize(text), at)).toEqual(entities.map((e) => e.negated));
    },
  );
});

describe("duration", () => {
  test.each(
    cases<{ text: string; days: number | null; vague: boolean; span: string | null }>("duration"),
  )("$text", ({ text, days, vague, span }) => {
    const result = parseDuration(text);
    expect({ ...result, span: result.span && text.slice(...result.span) }).toEqual({
      days,
      vague,
      span,
    });
  });
});

describe("severity", () => {
  test.each(cases<{ text: string; entity: string | null; severity: string | null }>("severity"))(
    "$text ($entity)",
    ({ text, entity, severity }) => {
      expect(parseSeverity(text, entity ? spans(text, [entity])[0] : undefined)).toBe(severity);
    },
  );
});

describe("frequency", () => {
  test.each(cases<{ text: string; frequency: string | null }>("frequency"))(
    "$text",
    ({ text, frequency }) => {
      expect(parseFrequency(text)).toBe(frequency);
    },
  );
});

test("never throws", () => {
  const at = fc.integer({ min: -3, max: 40 });
  fc.assert(
    fc.property(fc.string({ unit: "binary" }), at, at, (text, start, end) => {
      expect(detectNegation(tokenize(text), [[start, end]])).toHaveLength(1);
      parseDuration(text);
      parseSeverity(text, [start, end]);
      parseFrequency(text);
    }),
  );
});
