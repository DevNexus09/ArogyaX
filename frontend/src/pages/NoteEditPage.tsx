import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router";

import { Page } from "../components/Page";
import {
  Alert,
  Button,
  buttonClass,
  Dialog,
  EmptyState,
  Spinner,
  TextArea,
  TextField,
  useToast,
} from "../components/ui";
import { NOTE_BODY_MAX, NOTE_TITLE_MAX, noteErrors, splitList } from "../lib/validation";
import { useDraft } from "../security/draft";
import { useRow } from "../sync/hooks";
import { localDelete, localWrite } from "../sync/repository";
import type { Row } from "../sync/tables";

function NoteForm({ note }: { note: Row<"personal_notes"> | null }) {
  const { t } = useTranslation();
  const { notify } = useToast();
  const navigate = useNavigate();
  const [seen, setSeen] = useState(note); // the note as it was when editing began
  const [title, setTitle] = useState(note?.title ?? "");
  const [body, setBody] = useState(note?.body ?? "");
  const [tags, setTags] = useState(note?.tags.join(", ") ?? "");
  const [errors, setErrors] = useState<ReturnType<typeof noteErrors>>({});
  const [failed, setFailed] = useState(false);
  const [confirming, setConfirming] = useState(false);
  useDraft(`note:${note?.id ?? "new"}`, { seen, title, body, tags }, (draft) => {
    setSeen(draft.seen);
    setTitle(draft.title);
    setBody(draft.body);
    setTags(draft.tags);
  });

  async function run(action: () => Promise<unknown>, message: string) {
    setFailed(false);
    try {
      await action();
      notify(t(message));
      await navigate("/records/notes");
    } catch {
      setFailed(true);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    const fields = { title: title.trim(), body, tags: splitList(tags) };
    const problems = noteErrors(fields);
    setErrors(problems);
    if (Object.keys(problems).length) return;
    void run(
      () => localWrite("personal_notes", { id: seen?.id, ...fields }, seen ? { seen } : undefined),
      "common.savedLocally",
    );
  }

  return (
    <form noValidate onSubmit={submit} className="flex max-w-2xl flex-col gap-4">
      {failed && <Alert>{t("errors.storage")}</Alert>}
      {note?._sync.status === "conflict" && (
        <Alert tone="warning">
          {t("conflicts.noteNotice")}{" "}
          <Link to="/conflicts" className="underline">
            {t("conflicts.review")}
          </Link>
        </Alert>
      )}
      <TextField
        label={t("notes.noteTitle")}
        maxLength={NOTE_TITLE_MAX}
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        error={errors.title && t(errors.title)}
      />
      <TextArea
        label={t("notes.body")}
        rows={10}
        maxLength={NOTE_BODY_MAX}
        value={body}
        onChange={(e) => setBody(e.target.value)}
      />
      <TextField
        label={t("notes.tags")}
        hint={t("profile.listHint")}
        value={tags}
        onChange={(e) => setTags(e.target.value)}
        error={errors.tags && t(errors.tags)}
      />
      <div className="flex flex-wrap gap-3">
        <Button type="submit">{t("common.save")}</Button>
        <Link to="/records/notes" className={buttonClass("secondary")}>
          {t("common.cancel")}
        </Link>
        {seen && note?._sync.status !== "conflict" && (
          <Button variant="ghost" className="ml-auto" onClick={() => setConfirming(true)}>
            {t("common.delete")}
          </Button>
        )}
      </div>
      <Dialog
        open={confirming}
        title={t("notes.deleteTitle")}
        onClose={() => setConfirming(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirming(false)}>
              {t("common.cancel")}
            </Button>
            <Button
              variant="danger"
              onClick={() =>
                seen && void run(() => localDelete("personal_notes", seen.id), "notes.deleted")
              }
            >
              {t("common.delete")}
            </Button>
          </>
        }
      >
        {t("notes.deleteText")}
      </Dialog>
    </form>
  );
}

function ExistingNote({ id }: { id: string }) {
  const { t } = useTranslation();
  const note = useRow("personal_notes", id);
  if (note === undefined) return <Spinner label={t("common.loading")} />;
  if (!note || note.deleted_at) return <EmptyState title={t("notes.gone")} />;
  return <NoteForm note={note} />;
}

export function NoteEditPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  return (
    <Page title={t(id ? "notes.edit" : "notes.new")}>
      {id ? <ExistingNote key={id} id={id} /> : <NoteForm note={null} />}
    </Page>
  );
}
