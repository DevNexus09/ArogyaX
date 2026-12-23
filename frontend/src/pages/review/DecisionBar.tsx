import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { api, ApiFailure, unwrap } from "../../api/client";
import { useAuth } from "../../auth/useAuth";
import { Alert, Button, Card, TextArea, useToast } from "../../components/ui";
import { errorKeys } from "../../lib/api-errors";
import { itemQuery, queueQuery, type ReviewItem } from "./api";

/** Decides on the exact version on screen. The server refuses it if that is no longer current. */
export function DecisionBar({ item }: { item: ReviewItem }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const { notify } = useToast();
  const queryClient = useQueryClient();
  const [comment, setComment] = useState("");
  const [commentMissing, setCommentMissing] = useState(false);
  const decide = useMutation({
    mutationFn: async (decision: "approved" | "changes_requested") =>
      unwrap(
        await api.POST("/api/v1/review/versions/{version_id}/decision", {
          params: { path: { version_id: item.current.id } },
          body: { decision, comment: comment.trim() },
        }),
      ),
    onSuccess: (saved) => {
      queryClient.setQueryData(itemQuery(saved.id).queryKey, saved);
      void queryClient.invalidateQueries({ queryKey: queueQuery.queryKey });
      notify(t(`review.saved.${saved.status}`));
      setComment("");
    },
  });

  if (user?.role !== "reviewer") return <Alert tone="info">{t("review.readOnly")}</Alert>;
  if (!user.full_name || !user.bmdc_reg_no) {
    return <Alert tone="warning">{t("review.noIdentity")}</Alert>;
  }

  const { error } = decide;
  const conflict = error instanceof ApiFailure && error.status === 409 ? error : null;
  return (
    <Card title={t("review.decision")}>
      <div className="flex flex-col gap-3">
        <TextArea
          label={t("review.comment")}
          hint={t("review.commentHint")}
          error={commentMissing ? t("review.commentRequired") : undefined}
          rows={3}
          maxLength={4000}
          value={comment}
          onChange={(e) => {
            setComment(e.target.value);
            setCommentMissing(false);
          }}
        />
        {conflict && (
          <Alert>
            {t("review.conflict")} <span lang="en">{conflict.message}</span>
          </Alert>
        )}
        {error && !conflict && <Alert>{t(errorKeys(error).form ?? "errors.generic")}</Alert>}
        <p className="text-sm text-muted">
          {t("review.recordedAs", { name: user.full_name, bmdc: user.bmdc_reg_no })}
        </p>
        <div className="flex flex-wrap gap-3">
          <Button disabled={decide.isPending} onClick={() => decide.mutate("approved")}>
            {t("review.approve")}
          </Button>
          <Button
            variant="secondary"
            disabled={decide.isPending}
            onClick={() => {
              if (comment.trim()) decide.mutate("changes_requested");
              else setCommentMissing(true);
            }}
          >
            {t("review.requestChanges")}
          </Button>
        </div>
      </div>
    </Card>
  );
}
