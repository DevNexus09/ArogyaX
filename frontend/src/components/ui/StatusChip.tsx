import { clsx } from "clsx";
import { useTranslation } from "react-i18next";

export type SyncChipKind = "local" | "pending" | "synced" | "failed";

// Icon + text, never colour alone (WCAG 1.4.1).
const KINDS: Record<SyncChipKind, { icon: string; className: string }> = {
  local: { icon: "●", className: "text-sync-local" },
  pending: { icon: "↻", className: "text-sync-pending" },
  synced: { icon: "✓", className: "text-sync-synced" },
  failed: { icon: "!", className: "text-sync-failed" },
};

export function StatusChip({ kind }: { kind: SyncChipKind }) {
  const { t } = useTranslation();
  const { icon, className } = KINDS[kind];
  return (
    <span
      data-kind={kind}
      className={clsx(
        "inline-flex items-center gap-1 rounded-full border border-current px-2.5 py-0.5 text-sm font-medium",
        className,
      )}
    >
      <span aria-hidden="true">{icon}</span>
      {t(`sync.status.${kind}`)}
    </span>
  );
}
