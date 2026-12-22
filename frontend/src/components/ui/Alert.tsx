import { clsx } from "clsx";
import type { ReactNode } from "react";

const TONES = {
  danger: "border-danger bg-danger-soft text-danger",
  warning: "border-warning bg-warning-soft text-warning",
  success: "border-success bg-success-soft text-success",
  info: "border-info bg-info-soft text-info",
} as const;

/** Inline message about the page or form. Errors interrupt; everything else waits its turn. */
export function Alert({
  tone = "danger",
  children,
}: {
  tone?: keyof typeof TONES;
  children: ReactNode;
}) {
  return (
    <div
      role={tone === "danger" ? "alert" : "status"}
      className={clsx("rounded-control border px-3 py-2", TONES[tone])}
    >
      {children}
    </div>
  );
}
