import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { Page } from "../components/Page";
import { Badge, buttonClass, EmptyState, Spinner, StatusChip } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { chipKind, useRows } from "../sync/hooks";

export function NotesPage() {
  const { t, i18n } = useTranslation();
  const notes = useRows("personal_notes");
  const add = (
    <Link to="/records/notes/new" className={buttonClass()}>
      {t("notes.new")}
    </Link>
  );
  return (
    <Page title={t("notes.title")} actions={notes?.length ? add : undefined}>
      {!notes && <Spinner label={t("common.loading")} />}
      {notes?.length === 0 && (
        <EmptyState title={t("notes.empty")} description={t("notes.intro")} action={add} />
      )}
      {!!notes?.length && (
        <ul className="flex flex-col gap-3">
          {notes.map((note) => (
            <li key={note.id} className="rounded-card border border-line bg-raised p-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <h2 className="min-w-0 text-lg font-semibold break-words">
                  <Link to={`/records/notes/${note.id}`} className="hover:underline">
                    {note.title}
                  </Link>
                </h2>
                <StatusChip kind={chipKind(note._sync.status)} />
              </div>
              <p className="line-clamp-2 break-words whitespace-pre-line text-muted">{note.body}</p>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted">
                <time dateTime={note.updated_at}>
                  {formatDateTime(note.updated_at, i18n.language)}
                </time>
                {note.tags.map((tag) => (
                  <Badge key={tag}>{tag}</Badge>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Page>
  );
}
