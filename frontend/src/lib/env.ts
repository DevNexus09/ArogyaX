// Typed access to build-time env. Only VITE_* values reach the browser — never put a secret here.
export const env = {
  // The API's origin (e.g. the Railway URL), without a path: generated client paths already start
  // with /api/v1. Unset in local dev: "" means same origin, served by the Vite proxy (Task 2.5).
  apiBaseUrl: import.meta.env.VITE_API_BASE_URL ?? "",
} as const;
