import { createContext, use } from "react";

export interface ToastOptions {
  action?: { label: string; onClick: () => void };
  /** Stays until dismissed (e.g. "new version available"). */
  sticky?: boolean;
}

export interface ToastApi {
  notify: (message: string, options?: ToastOptions) => void;
}

export const ToastContext = createContext<ToastApi | null>(null);

export function useToast(): ToastApi {
  const ctx = use(ToastContext);
  if (!ctx) throw new Error("useToast needs <ToastProvider>");
  return ctx;
}
