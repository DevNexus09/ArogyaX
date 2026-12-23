import { queryOptions, useQueries, useQuery } from "@tanstack/react-query";

import { api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";
import type { Body } from "./content";

export type ReviewItem = components["schemas"]["ReviewItemOut"];
export type QueueItem = components["schemas"]["QueueItemOut"];
export type ItemType = QueueItem["item_type"];
export type ReviewStatus = QueueItem["status"];

// In the order the doctor reviews them (Task 4.8).
export const TYPES: ItemType[] = [
  "symptom",
  "safety_rule",
  "workflow",
  "template",
  "guidance",
  "consent_text",
];
export const STATUSES: ReviewStatus[] = ["in_review", "changes_requested", "approved"];

export const queueQuery = queryOptions({
  queryKey: ["review", "queue"],
  queryFn: async () => unwrap(await api.GET("/api/v1/review/queue")),
});

export const itemQuery = (id: string) =>
  queryOptions({
    queryKey: ["review", "item", id],
    queryFn: async () =>
      unwrap(
        await api.GET("/api/v1/review/items/{item_id}", { params: { path: { item_id: id } } }),
      ),
  });

/** The items behind "type:key" references. `missing` lists those that could not be loaded. */
export function useReferenced(refs: string[]) {
  const queue = useQuery({ ...queueQuery, enabled: refs.length > 0 });
  const ids = new Map(queue.data?.map((i) => [`${i.item_type}:${i.item_key}`, i.id]));
  const known = refs.filter((ref) => ids.has(ref));
  const results = useQueries({
    queries: known.map((ref) => ({
      ...itemQuery(ids.get(ref) as string),
      // Rules share symptoms and texts: asking again for each rule would hit the rate limit.
      staleTime: 10 * 60_000,
    })),
  });
  const bodies = new Map<string, Body>();
  known.forEach((ref, i) => {
    const body = results[i]?.data?.current.body;
    if (body) bodies.set(ref, body);
  });
  const pending = refs.length > 0 && (queue.isPending || results.some((r) => r.isPending));
  return {
    bodies,
    pending,
    missing: pending ? [] : refs.filter((ref) => !bodies.has(ref)),
    retry: () => {
      void queue.refetch();
      for (const result of results) if (result.isError) void result.refetch();
    },
  };
}
