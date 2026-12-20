// Typed access to build-time env. Only VITE_* values reach the browser — never put a secret here.
export const env = {
  // Unset in local dev: the Vite proxy serves the API on the same origin (Task 2.5).
  apiBaseUrl: import.meta.env.VITE_API_BASE_URL ?? "/api/v1",
} as const;
