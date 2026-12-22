import type { ReactNode } from "react";

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-card border border-dashed border-line px-4 py-10 text-center">
      <p className="text-lg font-semibold">{title}</p>
      {description && <p className="max-w-prose text-muted">{description}</p>}
      {action}
    </div>
  );
}
