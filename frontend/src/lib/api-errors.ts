import { ApiFailure } from "../api/client";
import type { Errors } from "./validation";

interface Detail {
  loc?: unknown[];
  msg?: string;
}

/** Turns a failed API call into i18n keys: one for the form, and one per field. */
export function errorKeys(cause: unknown): { form?: string; fields: Errors } {
  if (!(cause instanceof ApiFailure)) return { form: "errors.network", fields: {} };
  const { status, body } = cause;
  if (status === 429) return { form: "errors.tooMany", fields: {} };
  if (status !== 422) return { form: "errors.generic", fields: {} };

  const fields: Errors = {};
  if (/too common/i.test(body?.error.message ?? "")) fields.password = "errors.passwordCommon";
  const details = body?.error.details;
  for (const detail of Array.isArray(details) ? (details as Detail[]) : []) {
    const name = detail.loc?.at(-1);
    if (/password/i.test(detail.msg ?? "")) {
      // The password policy is checked on the whole body, so its loc is just ["body"].
      fields.password = /common/i.test(detail.msg ?? "")
        ? "errors.passwordCommon"
        : "errors.passwordShort";
    } else if (typeof name === "string" && name !== "body") fields[name] = "errors.invalid";
  }
  return Object.keys(fields).length ? { fields } : { form: "errors.generic", fields };
}
