// Mirrors the server's rules (backend: auth/passwords.py, profiles/schemas.py) for quick feedback.
// Values returned are i18n keys. The server still checks everything.
import type { NoteFields, ProfileFields } from "../sync/tables";
import { todayInDhaka } from "./health";

export type Errors<K extends string = string> = Partial<Record<K, string>>;

export const PASSWORD_MIN = 10;
export const NOTE_TITLE_MAX = 200;
export const NOTE_BODY_MAX = 20_000;

export function passwordError(password: string, email = ""): string | undefined {
  if (password.length < PASSWORD_MIN) return "errors.passwordShort";
  if (email && password.toLowerCase() === email.toLowerCase()) return "errors.passwordIsEmail";
  return undefined;
}

export function emailError(email: string): string | undefined {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) ? undefined : "errors.email";
}

const BANGLA_ZERO = "০".charCodeAt(0);
/** "০১৭…" → "017…": people type numbers with a Bangla keyboard. */
export const asciiDigits = (text: string) =>
  text.replace(/[০-৯]/g, (d) => String(d.charCodeAt(0) - BANGLA_ZERO));

/** BD mobile number as +8801XXXXXXXXX, or null if it is not one. */
export function normalizeBdPhone(raw: string): string | null {
  let digits = asciiDigits(raw).replace(/[\s\-()]/g, "");
  if (digits.startsWith("01")) digits = `+88${digits}`;
  else if (digits.startsWith("8801")) digits = `+${digits}`;
  return /^\+8801[3-9]\d{8}$/.test(digits) ? digits : null;
}

export function profileErrors(p: ProfileFields): Errors<keyof ProfileFields> {
  const errors: Errors<keyof ProfileFields> = {};
  const outside = (v: number | null, min: number, max: number) =>
    v !== null && !(v >= min && v <= max); // also catches NaN
  if (p.date_of_birth && (p.date_of_birth < "1900-01-01" || p.date_of_birth > todayInDhaka())) {
    errors.date_of_birth = "errors.dateOfBirth";
  }
  if (outside(p.height_cm, 30, 250)) errors.height_cm = "errors.height";
  if (outside(p.weight_kg, 1, 400)) errors.weight_kg = "errors.weight";
  for (const key of ["phone", "emergency_contact_phone"] as const) {
    if (p[key] && !normalizeBdPhone(p[key])) errors[key] = "errors.phone";
  }
  for (const key of ["known_conditions", "allergies"] as const) {
    if (p[key].length > 30 || p[key].some((s) => s.length > 100)) errors[key] = "errors.list";
  }
  return errors;
}

export function noteErrors(note: NoteFields): Errors<keyof NoteFields> {
  const errors: Errors<keyof NoteFields> = {};
  if (!note.title.trim()) errors.title = "errors.required";
  if (note.tags.length > 20 || note.tags.some((t) => t.length > 50)) errors.tags = "errors.list";
  return errors;
}

/** "a, b\n c" → ["a", "b", "c"] */
export const splitList = (text: string) => [
  ...new Set(
    text
      .split(/[,\n،]/)
      .map((s) => s.trim())
      .filter(Boolean),
  ),
];
