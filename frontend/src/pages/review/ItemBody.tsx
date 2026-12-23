import { Fragment } from "react";
import { useTranslation } from "react-i18next";

import type { SafetyRule } from "../../ai/safety/evaluator";
import { Markdown } from "../../components/Markdown";
import type { ReviewItem } from "./api";
import { ruleSentence, type Body, type Workflow } from "./content";

type Bodies = Map<string, Body>;

/** The same text in the three languages, side by side. */
function Texts({ body }: { body: Body | undefined }) {
  const { t } = useTranslation();
  const text = (body?.text ?? {}) as Record<string, string>;
  return (
    <div className="grid gap-3 md:grid-cols-3">
      {(["bn", "en", "banglish"] as const).map((lang) => (
        <div key={lang} className="rounded-control border border-line p-3">
          <p className="mb-1 text-sm text-muted">{t(`review.lang.${lang}`)}</p>
          <p lang={lang === "banglish" ? "bn-Latn" : lang} className="whitespace-pre-line">
            {text[lang]}
          </p>
        </div>
      ))}
    </div>
  );
}

/** Every field, so nothing the doctor approves is left unseen. */
function Fields({ body, skip = [] }: { body: Body; skip?: string[] }) {
  const { t } = useTranslation();
  const show = (value: unknown) => {
    if (value === null || value === "") return t("review.none");
    if (Array.isArray(value))
      return value.length ? value.map(String).join(" · ") : t("review.none");
    return typeof value === "object" ? JSON.stringify(value) : String(value);
  };
  return (
    <dl className="grid gap-x-4 gap-y-2 sm:grid-cols-[auto_1fr]">
      {Object.entries(body)
        .filter(([key]) => !skip.includes(key))
        .map(([key, value]) => (
          <Fragment key={key}>
            {/* A field added to the schema later still shows, under its raw name. */}
            <dt className="text-muted">{t(`review.field.${key}`, { defaultValue: key })}</dt>
            <dd className="break-words">{show(value)}</dd>
          </Fragment>
        ))}
    </dl>
  );
}

function RuleBody({ rule, bodies }: { rule: SafetyRule & Body; bodies: Bodies }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "bn" ? "bn" : "en";
  const label = (code: string) => String(bodies.get(`symptom:${code}`)?.[`label_${lang}`] ?? code);
  return (
    <>
      <p className="text-lg">{ruleSentence(rule, t, label)}</p>
      <h3 className="font-semibold">{t("review.patientSees")}</h3>
      <Texts body={bodies.get(`template:${rule.template_id}`)} />
      <Fields body={rule} skip={["when", "severity", "action"]} />
    </>
  );
}

function WorkflowBody({ flow, bodies }: { flow: Workflow & Body; bodies: Bodies }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language === "bn" ? "bn" : "en";
  const label = (code: string) => String(bodies.get(`symptom:${code}`)?.[`label_${lang}`] ?? code);
  const { n, symptoms } = flow.entry.any_n;
  return (
    <>
      <p>{t("review.workflow.entry", { n, symptoms: symptoms.map(label).join(", ") })}</p>
      <ol className="flex list-decimal flex-col gap-4 pl-6">
        {flow.slots.map((slot) => (
          <li key={slot.id}>
            <Texts body={bodies.get(`template:${slot.question_template_id}`)} />
            <p className="mt-1 text-sm break-words text-muted">
              {[
                slot.id,
                t(`review.workflow.${slot.type}`),
                t(slot.required ? "review.workflow.required" : "review.workflow.optional"),
                slot.range && t("review.workflow.range", slot.range),
                slot.enum_values?.join(" / "),
                slot.true_if_gte !== undefined &&
                  t("review.workflow.trueIfGte", { value: slot.true_if_gte }),
                t("review.workflow.sources", { sources: slot.sources.join(", ") }),
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </li>
        ))}
      </ol>
      <h3 className="font-semibold">{t("review.workflow.missing")}</h3>
      <Texts body={bodies.get(`template:${flow.missing_required_template_id}`)} />
      <h3 className="font-semibold">{t("review.workflow.outOfRange")}</h3>
      <Texts body={bodies.get(`template:${flow.out_of_range_template_id}`)} />
      <Fields body={flow} skip={["entry", "slots"]} />
    </>
  );
}

export function ItemBody({ item, bodies }: { item: ReviewItem; bodies: Bodies }) {
  const { body } = item.current;
  switch (item.item_type) {
    case "safety_rule":
      return <RuleBody rule={body as SafetyRule & Body} bodies={bodies} />;
    case "workflow":
      return <WorkflowBody flow={body as Workflow & Body} bodies={bodies} />;
    case "template":
      return (
        <>
          <Texts body={body} />
          <Fields body={body} skip={["text"]} />
        </>
      );
    case "guidance":
    case "consent_text":
      return (
        <>
          <Markdown body={String(body.markdown)} lang={String(body.lang)} />
          <Fields body={body.frontmatter as Body} skip={["sources"]} />
        </>
      );
    case "symptom":
      return <Fields body={body} />;
  }
}
