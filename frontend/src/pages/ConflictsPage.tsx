import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Page } from "../components/Page";
import { Button, Card, EmptyState, Spinner, TextArea, useToast } from "../components/ui";
import { NOTE_BODY_MAX } from "../lib/validation";
import { useConflicts } from "../sync/hooks";
import { resolveConflict, type Conflict, type Resolution } from "../sync/repository";
import type { NoteFields } from "../sync/tables";
import { ConflictTable } from "./ConflictTable";

function MergeEditor({
  conflict,
  onSave,
  onCancel,
}: {
  conflict: Conflict;
  onSave: (body: string) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const [body, setBody] = useState(() => {
    const mine = (conflict.local as unknown as NoteFields).body;
    const theirs = (conflict.server as unknown as NoteFields).body;
    return mine === theirs ? mine : `${mine}\n\n${theirs}`.trim().slice(0, NOTE_BODY_MAX);
  });
  return (
    <div className="mt-4 flex flex-col gap-3">
      <TextArea
        label={t("conflicts.mergedText")}
        hint={t("conflicts.mergeHint")}
        rows={10}
        maxLength={NOTE_BODY_MAX}
        value={body}
        onChange={(e) => setBody(e.target.value)}
      />
      <div className="flex flex-wrap gap-3">
        <Button onClick={() => onSave(body)}>{t("conflicts.saveMerged")}</Button>
        <Button variant="secondary" onClick={onCancel}>
          {t("common.cancel")}
        </Button>
      </div>
    </div>
  );
}

function ConflictCard({ conflict }: { conflict: Conflict }) {
  const { t } = useTranslation();
  const { notify } = useToast();
  const [merging, setMerging] = useState(false);
  const isNote = conflict.table === "personal_notes";
  const title = isNote
    ? (conflict.local as unknown as NoteFields).title
    : t(`conflicts.tables.${conflict.table}`);

  const resolve = (choice: Resolution) =>
    void resolveConflict(conflict, choice).then(
      () => notify(t("conflicts.resolved")),
      () => notify(t("errors.storage")),
    );

  return (
    <Card title={title}>
      <ConflictTable conflict={conflict} />
      {merging ? (
        <MergeEditor
          conflict={conflict}
          onSave={(body) => resolve({ kind: "merge", fields: { body } })}
          onCancel={() => setMerging(false)}
        />
      ) : (
        <div className="mt-4 flex flex-wrap gap-3">
          <Button onClick={() => resolve({ kind: "mine" })}>{t("conflicts.keepMine")}</Button>
          <Button variant="secondary" onClick={() => resolve({ kind: "server" })}>
            {t("conflicts.useServer")}
          </Button>
          {isNote && !conflict.local.deleted_at && !conflict.server.deleted_at && (
            <Button variant="ghost" onClick={() => setMerging(true)}>
              {t("conflicts.merge")}
            </Button>
          )}
        </div>
      )}
    </Card>
  );
}

export function ConflictsPage() {
  const { t } = useTranslation();
  const conflicts = useConflicts();
  return (
    <Page title={t("conflicts.title")}>
      {!conflicts && <Spinner label={t("common.loading")} />}
      {conflicts?.length === 0 && <EmptyState title={t("conflicts.none")} />}
      {!!conflicts?.length && <p>{t("conflicts.intro")}</p>}
      {conflicts?.map((conflict) => (
        <ConflictCard key={conflict.op_id} conflict={conflict} />
      ))}
    </Page>
  );
}
