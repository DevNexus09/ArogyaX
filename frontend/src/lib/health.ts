// Age and BMI for display, computed on the device so they also work offline.
// Same rules as backend/app/modules/profiles/schemas.py.

export function todayInDhaka(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Dhaka" }).format(now); // YYYY-MM-DD
}

/** Whole years. A 29 February birthday counts from 1 March in non-leap years. */
export function ageYears(dob: string | null | undefined, today: string = todayInDhaka()) {
  if (!dob) return null;
  const years = Number(today.slice(0, 4)) - Number(dob.slice(0, 4));
  return today.slice(5) < dob.slice(5) ? years - 1 : years;
}

export function bmi(heightCm: number | null | undefined, weightKg: number | null | undefined) {
  if (!heightCm || !weightKg) return null;
  const metres = heightCm / 100;
  return Math.round((weightKg / (metres * metres)) * 10 + 1e-9) / 10;
}
