import { readFileSync } from "node:fs";
import { expect, it, test } from "vitest";
import { evaluate, type SafetyRule, type SafetyState } from "./evaluator";

// Vitest runs from frontend/. The Python suite reads the same two files.
const read = (path: string) => readFileSync(`../content/${path}`, "utf8");

interface Case {
  name: string;
  state: SafetyState;
  expected: string[];
  rules?: SafetyRule[];
}

const { items: rules } = JSON.parse(read("safety/rules.json")) as { items: SafetyRule[] };
const cases = read("fixtures/safety/cases.jsonl")
  .trim()
  .split("\n")
  .map((line) => JSON.parse(line) as Case);

test.each(cases)("$name", ({ state, expected, rules: own }) => {
  expect(evaluate(own ?? rules, state).map((t) => t.rule_id)).toEqual(expected);
});

it("carries what the app needs to act", () => {
  expect(evaluate(rules, { symptoms: { SYM_SEIZURE: { present: true } } })).toEqual([
    {
      rule_id: "RF_SEIZURE",
      severity: "emergency",
      action: "call_999",
      template_id: "emergency_seizure",
    },
  ]);
});

it("treats an unknown condition as an error, not a silent miss", () => {
  const broken = { ...rules[0], when: { typo: 1 } } as unknown as SafetyRule;
  expect(() => evaluate([broken], { symptoms: {} })).toThrow(/condition/);
});
