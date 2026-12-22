import { useTranslation } from "react-i18next";

import type { Conflict } from "../sync/repository";
import { SYNC_TABLES } from "../sync/tables";

/** Local and server values side by side; fields that differ are marked in words and colour. */
export function ConflictTable({ conflict }: { conflict: Conflict }) {
  const { t } = useTranslation();
  const { table, local, server } = conflict;

  function show(side: object, field: string): string {
    const value = (side as Record<string, unknown>)[field];
    if (Array.isArray(value)) return value.join(", ");
    if (field === "sex") return t(`profile.sexes.${String(value)}`);
    if (field === "preferred_reply_script") return t(`profile.scripts.${String(value)}`);
    return value === null || value === undefined ? "" : String(value);
  }
  const labels = table === "personal_notes" ? "notes.fields" : "profile";
  const deleted = (side: { deleted_at: string | null }) =>
    side.deleted_at && <span className="ml-2 text-danger">({t("conflicts.deleted")})</span>;

  return (
    <div className="overflow-x-auto">
      <table className="w-full table-fixed border-collapse text-left text-sm">
        <thead>
          <tr className="border-b border-line">
            <th scope="col" className="w-1/4 py-2 pr-2">
              {t("conflicts.field")}
            </th>
            <th scope="col" className="py-2 pr-2">
              {t("conflicts.mine")}
              {deleted(local)}
            </th>
            <th scope="col" className="py-2">
              {t("conflicts.server")}
              {deleted(server)}
            </th>
          </tr>
        </thead>
        <tbody>
          {SYNC_TABLES[table].fields.map((field) => {
            const mine = show(local, field);
            const theirs = show(server, field);
            const differs = mine !== theirs;
            return (
              <tr key={field} className={differs ? "bg-warning-soft align-top" : "align-top"}>
                <th scope="row" className="py-2 pr-2 font-medium break-words">
                  {t(`${labels}.${field}`)}
                  {differs && (
                    <span className="block font-normal text-warning">{t("conflicts.differs")}</span>
                  )}
                </th>
                <td className="py-2 pr-2 break-words whitespace-pre-line">{mine || "–"}</td>
                <td className="py-2 break-words whitespace-pre-line">{theirs || "–"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
