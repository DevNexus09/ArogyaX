import createClient, { type Middleware } from "openapi-fetch";

import { env } from "../lib/env";
import type { components, paths } from "./schema";

/** Body of every non-2xx JSON response from the API. */
export type ApiError = components["schemas"]["ErrorOut"];

/**
 * Placeholder for Phase 2: attach the in-memory access token as `Authorization: Bearer …`
 * and, on a 401, rotate the refresh token once and retry.
 */
export const authMiddleware: Middleware = {
  onRequest({ request }) {
    return request;
  },
};

/** Typed API client. Paths, params, bodies and responses come from the generated schema. */
export const api = createClient<paths>({ baseUrl: env.apiBaseUrl });
api.use(authMiddleware);
