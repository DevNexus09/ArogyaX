import { useQuery } from "@tanstack/react-query";
import { useId } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { Page } from "../../components/Page";
import { buttonClass, Card } from "../../components/ui";
import { queueQuery, TYPES, type ItemType, type QueueItem } from "./api";
import { Loaded } from "./Loaded";

function TypeProgress({ type, items }: { type: ItemType; items: QueueItem[] }) {
  const { t } = useTranslation();
  const id = useId();
  const total = items.length;
  const done = items.filter((i) => i.status === "approved").length;
  // Rounded down: 100% must mean that nothing is left.
  const percent = total ? Math.floor((done / total) * 100) : 0;
  return (
    <li className="flex flex-col gap-1">
      <div className="flex justify-between gap-3">
        <span id={id}>{t(`review.type.${type}`)}</span>
        <span className="text-muted">{t("review.approvedOf", { done, total, percent })}</span>
      </div>
      <progress
        aria-labelledby={id}
        value={done}
        max={total || 1}
        className="h-2 w-full appearance-none overflow-hidden rounded-full border-0 bg-line [&::-moz-progress-bar]:bg-brand [&::-webkit-progress-bar]:bg-line [&::-webkit-progress-value]:bg-brand"
      />
    </li>
  );
}

function Progress({ items }: { items: QueueItem[] }) {
  const { t } = useTranslation();
  // Consent texts are served on their own, not from the content pack.
  const waiting = items.filter((i) => i.status !== "approved" && i.item_type !== "consent_text");
  return (
    <>
      <Card title={t("review.approvedByType")}>
        <ul className="flex flex-col gap-4">
          {TYPES.map((type) => (
            <TypeProgress
              key={type}
              type={type}
              items={items.filter((i) => i.item_type === type)}
            />
          ))}
        </ul>
      </Card>
      <Card title={t("review.blocking")}>
        {waiting.length === 0 ? (
          <p>{t("review.packReady")}</p>
        ) : (
          <>
            <p className="mb-3 text-sm text-muted">{t("review.blockingHint")}</p>
            {TYPES.map((type) => {
              const rows = waiting.filter((i) => i.item_type === type);
              return (
                rows.length > 0 && (
                  <details key={type} open={rows.length <= 20} className="border-t border-line">
                    <summary className="min-h-touch cursor-pointer py-2.5 font-medium">
                      {t(`review.type.${type}`)} ({rows.length})
                    </summary>
                    <ul>
                      {rows.map((item) => (
                        <li key={item.id}>
                          <Link
                            to={`/admin/review/items/${item.id}`}
                            className="flex min-h-touch items-center break-all pl-4 hover:bg-brand-soft"
                          >
                            {item.item_key}
                          </Link>
                        </li>
                      ))}
                    </ul>
                  </details>
                )
              );
            })}
          </>
        )}
      </Card>
    </>
  );
}

export function ReviewProgressPage() {
  const { t } = useTranslation();
  const queue = useQuery(queueQuery);
  return (
    <Page
      title={t("review.progress")}
      actions={
        <Link to="/admin/review" className={buttonClass("secondary")}>
          {t("review.toQueue")}
        </Link>
      }
    >
      <Loaded query={queue}>{(items) => <Progress items={items} />}</Loaded>
    </Page>
  );
}
