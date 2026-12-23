import { describe, expect, it } from "vitest";

import type { Condition } from "../../ai/safety/evaluator";
import i18n from "../../i18n";
import { diffLines, referencesOf, ruleSentence } from "./content";

const LABELS: Record<string, string> = {
  SYM_CHEST_PAIN: "Chest pain",
  SYM_COLD_SWEAT: "Cold sweat",
  SYM_BREATHLESSNESS: "Breathlessness",
  SYM_TB: "TB contact",
};
const label = (code: string) => LABELS[code] ?? code;
const sentence = (when: Condition, lang = "en") =>
  ruleSentence(
    { when, severity: "emergency", action: "call_999" },
    i18n.getFixedT(lang, null),
    label,
  );
const pain = { symptom: "SYM_CHEST_PAIN" };
const sweat = { symptom: "SYM_COLD_SWEAT" };
const breath = { symptom: "SYM_BREATHLESSNESS" };

describe("ruleSentence", () => {
  it.each<[string, Condition, string]>([
    ["one symptom", pain, "chest pain is present"],
    [
      "a nested group",
      { all: [pain, { any: [sweat, breath] }] },
      "chest pain is present AND (cold sweat OR breathlessness)",
    ],
    [
      "a top-level choice",
      { any: [pain, sweat] },
      "chest pain is present OR cold sweat is present",
    ],
    [
      "severity and duration",
      { symptom: "SYM_CHEST_PAIN", severity_gte: "severe", duration_days_gte: 3 },
      "chest pain is present (severe, for 3 days or more)",
    ],
    [
      "limits stay visible inside a group",
      { all: [pain, { any: [{ symptom: "SYM_COLD_SWEAT", duration_days_lte: 2 }, breath] }] },
      "chest pain is present AND (cold sweat (for 2 days or less) OR breathlessness)",
    ],
    [
      "a severity that is not the highest",
      { symptom: "SYM_CHEST_PAIN", severity_gte: "moderate" },
      "chest pain is present (moderate or worse)",
    ],
    [
      "an absent symptom inside a group",
      { all: [pain, { any: [{ symptom: "SYM_COLD_SWEAT", present: false }, breath] }] },
      "chest pain is present AND (cold sweat is not present OR breathlessness)",
    ],
    [
      "not",
      { all: [pain, { not: { any: [sweat, breath] } }] },
      "chest pain is present AND NOT (cold sweat OR breathlessness)",
    ],
    [
      "age and sex",
      { all: [{ age_gte: 5, age_lt: 12 }, { sex: "female" }] },
      "age 5 or older and under 12 AND sex is female",
    ],
    ["an acronym", { symptom: "SYM_TB" }, "TB contact is present"],
  ])("writes %s", (_, when, expected) => {
    expect(sentence(when)).toBe(`IF ${expected} THEN emergency → call 999`);
  });

  it("shows a condition it does not know instead of hiding it", () => {
    expect(sentence({ pregnant: true } as unknown as Condition)).toContain('{"pregnant":true}');
    expect(sentence({ symptom: "SYM_TB", trend: "up" } as Condition)).toContain('"trend":"up"');
  });

  it("writes Bangla", () => {
    expect(sentence({ all: [pain, sweat] }, "bn")).toMatch(/^যদি .+ থাকে এবং .+ তাহলে জরুরি/);
  });
});

it("finds every item a rule and a workflow point to", () => {
  const rule = { template_id: "t1", when: { all: [pain, { not: { any: [sweat, pain] } }] } };
  expect(referencesOf("safety_rule", rule)).toEqual([
    "template:t1",
    "symptom:SYM_CHEST_PAIN",
    "symptom:SYM_COLD_SWEAT",
  ]);
  const workflow = {
    entry: { any_n: { n: 1, symptoms: ["SYM_A"] } },
    slots: [{ question_template_id: "q1" }, { question_template_id: "q2" }],
    missing_required_template_id: "t1",
    out_of_range_template_id: "t2",
  };
  expect(referencesOf("workflow", workflow)).toEqual([
    "template:q1",
    "template:q2",
    "template:t1",
    "template:t2",
    "symptom:SYM_A",
  ]);
  expect(referencesOf("symptom", {})).toEqual([]);
});

describe("diffLines", () => {
  const changed = (a: object, b: object) =>
    diffLines(a as Record<string, unknown>, b as Record<string, unknown>);

  it("marks whole Bangla words, and only the fields that changed", () => {
    const [line, ...rest] = changed(
      { id: "x", text: { bn: "আপনার জ্বর আছে" } },
      { id: "x", text: { bn: "আপনার কাশি আছে" } },
    );
    expect(rest).toEqual([]);
    expect(line?.field).toBe("text.bn");
    expect(line?.parts.filter((p) => p.removed).map((p) => p.text.trim())).toEqual(["জ্বর"]);
    expect(line?.parts.filter((p) => p.added).map((p) => p.text.trim())).toEqual(["কাশি"]);
  });

  it("covers nested, added and removed fields", () => {
    const fields = changed(
      { frontmatter: { sources: [{ name: "WHO" }] }, markdown: "a", old: 1 },
      { frontmatter: { sources: [{ name: "NHS" }] }, markdown: "a", new: false },
    ).map((l) => l.field);
    expect(fields).toEqual(["frontmatter.sources", "old", "new"]);
  });
});
