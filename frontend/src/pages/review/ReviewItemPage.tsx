import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";

import { Page } from "../../components/Page";
import { Alert, Badge, Button, buttonClass, Card, Spinner } from "../../components/ui";
import { formatDateTime } from "../../lib/format";
import { itemQuery, queueQuery, useReferenced, type ReviewItem } from "./api";
import { diffLines, referencesOf, type Body } from "./content";
import { DecisionBar } from "./DecisionBar";
import { ItemBody } from "./ItemBody";
import { Loaded } from "./Loaded";

const TONES = { in_review: "warning", changes_requested: "danger", approved: "success" } as const;

function Changes({ before, after }: { before: Body; after: Body }) {
  const { t } = useTranslation();
  return (
    <Card title={t("review.changes")}>
      <dl className="flex flex-col gap-3">
        {diffLines(before, after).map(({ field, parts }) => (
          <div key={field}>
            <dt className="text-sm text-muted">{field}</dt>
            <dd className="break-words whitespace-pre-line">
              {parts.map((part, i) =>
                part.added ? (
                  <ins key={i} className="bg-success-soft text-success">
                    {part.text}
                  </ins>
                ) : part.removed ? (
                  <del key={i} className="bg-danger-soft text-danger">
                    {part.text}
                  </del>
                ) : (
                  <span key={i}>{part.text}</span>
                ),
              )}
            </dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

function Item({ item }: { item: ReviewItem }) {
  const { t, i18n } = useTranslation();
  const queue = useQuery(queueQuery);
  const refs = useReferenced(referencesOf(item.item_type, item.current.body));
  const last = item.latest_decision;

  const sameType = queue.data?.filter((i) => i.item_type === item.item_type) ?? [];
  const here = sameType.findIndex((i) => i.id === item.id);
  // The next one after this item, then from the top again.
  const next = [...sameType.slice(here + 1), ...sameType.slice(0, Math.max(here, 0))].find(
    (i) => i.status === "in_review",
  );

  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <Badge>{t(`review.type.${item.item_type}`)}</Badge>
        <Badge tone={TONES[item.status]}>{t(`review.statuses.${item.status}`)}</Badge>
      </div>
      {last && (
        <Card title={t("review.lastDecision")}>
          <p className="text-sm text-muted">
            {last.reviewer_name} · BMDC {last.reviewer_bmdc_no} ·{" "}
            {formatDateTime(last.decided_at, i18n.language)}
          </p>
          {last.comment && <p className="mt-1 whitespace-pre-line">{last.comment}</p>}
        </Card>
      )}
      {refs.pending ? (
        <Spinner label={t("common.loading")} />
      ) : (
        <>
          {item.previous_approved && (
            <Changes before={item.previous_approved.body} after={item.current.body} />
          )}
          <Card>
            <div className="flex flex-col gap-4">
              <ItemBody item={item} bodies={refs.bodies} />
            </div>
          </Card>
          {item.sources.length > 0 && (
            <Card title={t("review.sources")}>
              <ul className="flex flex-col gap-2">
                {item.sources.map((source) => (
                  <li key={source.url}>
                    <a
                      href={source.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-brand underline"
                    >
                      {source.name}
                    </a>{" "}
                    <span className="text-sm text-muted">{source.accessed}</span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
          {refs.missing.length > 0 ? (
            // Approving a rule without seeing its symptoms or patient text would be a blind approval.
            <Alert>
              {t("review.incomplete")} {refs.missing.join(", ")}{" "}
              <Button variant="ghost" onClick={refs.retry}>
                {t("common.retry")}
              </Button>
            </Alert>
          ) : (
            <DecisionBar key={item.current.id} item={item} />
          )}
        </>
      )}
      {next && (
        <Link
          to={`/admin/review/items/${next.id}`}
          className={buttonClass("secondary", "self-start")}
        >
          {t("review.next")}
        </Link>
      )}
    </>
  );
}

export function ReviewItemPage() {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  // "Next" is at the bottom: without this the next item would open at its Approve button.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [id]);
  const item = useQuery(itemQuery(id));
  return (
    <Page
      title={item.data?.item_key ?? t("review.title")}
      actions={
        <Link
          to={`/admin/review?type=${item.data?.item_type ?? "symptom"}`}
          className={buttonClass("ghost")}
        >
          {t("review.toQueue")}
        </Link>
      }
    >
      <Loaded query={item}>{(data) => <Item item={data} />}</Loaded>
    </Page>
  );
}
