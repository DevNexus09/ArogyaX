import { useQuery } from "@tanstack/react-query";
import { clsx } from "clsx";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";

import { Page } from "../../components/Page";
import { buttonClass, Card, Select } from "../../components/ui";
import { queueQuery, STATUSES, TYPES, type QueueItem } from "./api";
import { Loaded } from "./Loaded";

function Queue({ items }: { items: QueueItem[] }) {
  const { t } = useTranslation();
  // In the address, so that Back from an item returns to the same list.
  const [params, setParams] = useSearchParams();
  const type = TYPES.find((v) => v === params.get("type")) ?? "symptom";
  const status = STATUSES.find((v) => v === params.get("status")) ?? "in_review";
  const count = (a: string, b: string) =>
    items.filter((i) => i.item_type === a && i.status === b).length;
  const shown = items.filter((i) => i.item_type === type && i.status === status);
  return (
    <>
      <nav aria-label={t("review.types")}>
        <ul className="flex flex-wrap gap-2">
          {TYPES.map((v) => (
            <li key={v}>
              <Link
                to={{ search: `?type=${v}&status=${status}` }}
                replace
                aria-current={v === type ? "page" : undefined}
                className={clsx(
                  "flex min-h-touch items-center gap-2 rounded-control border px-3",
                  v === type
                    ? "border-brand bg-brand-soft font-semibold text-brand"
                    : "border-field hover:bg-brand-soft",
                )}
              >
                {t(`review.type.${v}`)} <span className="text-sm">{count(v, status)}</span>
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      <Select
        label={t("review.status")}
        value={status}
        onChange={(e) => setParams({ type, status: e.target.value }, { replace: true })}
        options={STATUSES.map((v) => ({
          value: v,
          label: `${t(`review.statuses.${v}`)} (${count(type, v)})`,
        }))}
      />
      <Card>
        {shown.length === 0 && <p className="text-muted">{t("review.empty")}</p>}
        <ul className="divide-y divide-line">
          {shown.map((item) => (
            <li key={item.id}>
              <Link
                to={`/admin/review/items/${item.id}`}
                className="flex min-h-touch items-center break-all hover:bg-brand-soft"
              >
                {item.item_key}
              </Link>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}

export function ReviewQueuePage() {
  const { t } = useTranslation();
  const queue = useQuery(queueQuery);
  return (
    <Page
      title={t("review.title")}
      actions={
        <Link to="/admin/review/progress" className={buttonClass("secondary")}>
          {t("review.progress")}
        </Link>
      }
    >
      <Loaded query={queue}>{(items) => <Queue items={items} />}</Loaded>
    </Page>
  );
}
