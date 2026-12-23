// Turns content JSON into something a doctor can read. Pure functions, no React.
import { diffArrays } from "diff";
import type { TFunction } from "i18next";

import type { Condition, SafetyRule } from "../../ai/safety/evaluator";
import type { ItemType } from "./api";

export type Body = Record<string, unknown>;

export interface Slot {
  id: string;
  type: "bool" | "int" | "enum";
  sources: string[];
  question_template_id: string;
  required: boolean;
  range?: { min: number; max: number };
  enum_values?: string[];
  true_if_gte?: number;
}
export interface Workflow {
  title: string;
  entry: { any_n: { n: number; symptoms: string[] } };
  slots: Slot[];
  missing_required_template_id: string;
  out_of_range_template_id: string;
  cooldown_hours: number;
}

function conditionSymptoms(condition: Condition): string[] {
  if ("symptom" in condition) return [condition.symptom];
  if ("not" in condition) return conditionSymptoms(condition.not);
  if ("all" in condition) return condition.all.flatMap(conditionSymptoms);
  if ("any" in condition) return condition.any.flatMap(conditionSymptoms);
  return [];
}

/** "type:key" of every item needed to show this one: symptom labels and patient texts. */
export function referencesOf(type: ItemType, body: Body): string[] {
  let templates: string[] = [];
  let symptoms: string[] = [];
  if (type === "safety_rule") {
    const rule = body as unknown as SafetyRule;
    templates = [rule.template_id];
    symptoms = conditionSymptoms(rule.when);
  } else if (type === "workflow") {
    const flow = body as unknown as Workflow;
    templates = [
      ...flow.slots.map((slot) => slot.question_template_id),
      flow.missing_required_template_id,
      flow.out_of_range_template_id,
    ];
    symptoms = flow.entry.any_n.symptoms;
  }
  return [
    ...new Set([
      ...templates.map((id) => `template:${id}`),
      ...symptoms.map((c) => `symptom:${c}`),
    ]),
  ];
}

const KNOWN_KEYS = new Set([
  ...["all", "any", "not", "symptom", "present", "severity_gte"],
  ...["duration_days_gte", "duration_days_lte", "age_lt", "age_gte", "sex"],
]);

/** "IF … THEN emergency → call 999", in the language of `t`. */
export function ruleSentence(
  rule: Pick<SafetyRule, "when" | "severity" | "action">,
  t: TFunction,
  label: (code: string) => string,
): string {
  const name = (code: string) => {
    const text = label(code);
    // "Chest pain" reads as "chest pain" mid-sentence; "TB contact" stays.
    return /^[A-Z][a-z]/.test(text) ? text.charAt(0).toLowerCase() + text.slice(1) : text;
  };

  const write = (c: Condition, nested: boolean): string => {
    // A doctor must never approve a condition that this function silently dropped.
    if (Object.keys(c).some((key) => !KNOWN_KEYS.has(key))) return JSON.stringify(c);
    if ("all" in c || "any" in c) {
      const [parts, word] =
        "all" in c ? [c.all, t("review.rule.and")] : [c.any, t("review.rule.or")];
      return parts.map((part) => group(part, nested)).join(` ${word} `);
    }
    if ("not" in c) return `${t("review.rule.not")} ${group(c.not, true)}`;
    if ("symptom" in c) {
      const limits = [
        c.severity_gte && t(`review.rule.severity.${c.severity_gte}`),
        c.duration_days_gte !== undefined && t("review.rule.daysGte", { n: c.duration_days_gte }),
        c.duration_days_lte !== undefined && t("review.rule.daysLte", { n: c.duration_days_lte }),
      ].filter(Boolean);
      const symptom = name(c.symptom);
      const state =
        c.present === false
          ? t("review.rule.absent", { symptom })
          : nested
            ? symptom
            : t("review.rule.present", { symptom });
      return limits.length ? `${state} (${limits.join(", ")})` : state;
    }
    if ("sex" in c) return t("review.rule.sex", { sex: t(`review.rule.sexes.${c.sex}`) });
    const { age_gte: from, age_lt: below } = c;
    if (from !== undefined && below !== undefined)
      return t("review.rule.ageRange", { from, below });
    if (from !== undefined) return t("review.rule.ageGte", { from });
    if (below !== undefined) return t("review.rule.ageLt", { below });
    return JSON.stringify(c);
  };
  /** Groups inside groups get brackets, so AND/OR can only be read one way. */
  const group = (c: Condition, nested: boolean): string =>
    "all" in c || "any" in c ? `(${write(c, true)})` : write(c, nested);

  return t("review.rule.sentence", {
    condition: write(rule.when, false),
    severity: t(`review.rule.severities.${rule.severity}`),
    action: t(`review.rule.actions.${rule.action}`),
  });
}

/** One entry per field; objects are opened so that a change is shown next to its field name. */
function fields(value: Body, prefix = ""): Map<string, string> {
  const out = new Map<string, string>();
  for (const [key, field] of Object.entries(value)) {
    const path = prefix + key;
    if (field !== null && typeof field === "object" && !Array.isArray(field)) {
      for (const [k, v] of fields(field as Body, `${path}.`)) out.set(k, v);
    } else if (Array.isArray(field) && field.every((v) => typeof v === "string")) {
      out.set(path, field.join(", "));
    } else out.set(path, typeof field === "string" ? field : JSON.stringify(field));
  }
  return out;
}

export interface DiffPart {
  text: string;
  added: boolean;
  removed: boolean;
}

/** Word-level changes of every field that differs. */
export function diffLines(before: Body, after: Body): { field: string; parts: DiffPart[] }[] {
  const old = fields(before);
  const now = fields(after);
  // Split on spaces ourselves: diffWords() only knows Latin letters and would cut Bangla words.
  const words = (text = "") => text.split(/(\s+)/).filter(Boolean);
  return [...new Set([...old.keys(), ...now.keys()])]
    .filter((field) => old.get(field) !== now.get(field))
    .map((field) => ({
      field,
      parts: diffArrays(words(old.get(field)), words(now.get(field))).map((part) => ({
        text: part.value.join(""),
        added: part.added,
        removed: part.removed,
      })),
    }));
}
