// Evaluates the red-flag rules over what is known about the patient.
//
// ml/src/arogya_ml/safety/evaluator.py must behave the same: both run
// content/fixtures/safety/cases.jsonl. Anything unknown (symptom not mentioned, no severity,
// duration, age or sex) never satisfies a condition that asks for it.

const SEVERITY_ORDER = { emergency: 0, urgent: 1, see_doctor_soon: 2 };
const SYMPTOM_SEVERITY = { mild: 1, moderate: 2, severe: 3 };

export type RuleSeverity = keyof typeof SEVERITY_ORDER;
export type SymptomSeverity = keyof typeof SYMPTOM_SEVERITY;
export type SafetyAction = "call_999" | "go_to_hospital_now" | "see_doctor_24h" | "see_doctor_soon";

interface SymptomCondition {
  symptom: string;
  present?: boolean;
  severity_gte?: SymptomSeverity;
  duration_days_gte?: number;
  duration_days_lte?: number;
}

export type Condition =
  | { all: Condition[] }
  | { any: Condition[] }
  | { not: Condition }
  | SymptomCondition
  | { sex: string }
  | { age_lt?: number; age_gte?: number };

export interface SafetyRule {
  id: string;
  version: number;
  severity: RuleSeverity;
  description_en: string;
  when: Condition;
  template_id: string;
  action: SafetyAction;
  /** Among rules of the same severity, lower is shown first; rules without it come last. */
  first_aid_order?: number;
}

export interface SymptomState {
  /** false only when the patient denied it */
  present: boolean;
  severity?: string;
  duration_days?: number;
}

export interface SafetyState {
  symptoms: Record<string, SymptomState>;
  age_years?: number;
  sex?: string;
}

export interface Triggered {
  rule_id: string;
  severity: RuleSeverity;
  action: SafetyAction;
  template_id: string;
}

const severityLevel = (severity?: string) => SYMPTOM_SEVERITY[severity as SymptomSeverity] ?? 0;

/** An absent limit always passes; an unknown value never meets a limit. */
const atLeast = (value: number | undefined, limit: number | undefined) =>
  limit === undefined || (value !== undefined && value >= limit);
const atMost = (value: number | undefined, limit: number | undefined) =>
  limit === undefined || (value !== undefined && value <= limit);

function symptomHolds(condition: SymptomCondition, state: SafetyState): boolean {
  const symptom = state.symptoms[condition.symptom];
  return (
    symptom !== undefined &&
    symptom.present === (condition.present ?? true) &&
    severityLevel(symptom.severity) >= severityLevel(condition.severity_gte) &&
    atLeast(symptom.duration_days, condition.duration_days_gte) &&
    atMost(symptom.duration_days, condition.duration_days_lte)
  );
}

function holds(condition: Condition, state: SafetyState): boolean {
  if ("all" in condition) return condition.all.every((child) => holds(child, state));
  if ("any" in condition) return condition.any.some((child) => holds(child, state));
  if ("not" in condition) return !holds(condition.not, state);
  if ("symptom" in condition) return symptomHolds(condition, state);
  if ("sex" in condition) return state.sex === condition.sex;
  if ("age_lt" in condition || "age_gte" in condition) {
    const { age_lt: limit } = condition;
    const age = state.age_years;
    return (
      atLeast(age, condition.age_gte) && (limit === undefined || (age !== undefined && age < limit))
    );
  }
  throw new Error(`unknown condition: ${JSON.stringify(condition)}`);
}

/** Rules that fire: most severe first, then by first_aid_order (rules without it last), then id. */
export function evaluate(rules: SafetyRule[], state: SafetyState): Triggered[] {
  return rules
    .filter((rule) => holds(rule.when, state))
    .sort(
      (a, b) =>
        SEVERITY_ORDER[a.severity] - SEVERITY_ORDER[b.severity] ||
        (a.first_aid_order ?? Number.MAX_SAFE_INTEGER) -
          (b.first_aid_order ?? Number.MAX_SAFE_INTEGER) ||
        (a.id < b.id ? -1 : 1),
    )
    .map(({ id, severity, action, template_id }) => ({
      rule_id: id,
      severity,
      action,
      template_id,
    }));
}
