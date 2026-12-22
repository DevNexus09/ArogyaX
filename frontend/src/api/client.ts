import createClient from "openapi-fetch";

import { env } from "../lib/env";
import type { components, paths } from "./schema";

/** Body of every non-2xx JSON response from the API. */
export type ApiError = components["schemas"]["ErrorOut"];

export interface AuthHooks {
  getAccessToken: () => string | null;
  /** Gets a new access token (single-flight), or null when the session is over. */
  refresh: () => Promise<string | null>;
}

let auth: AuthHooks | null = null;

/** src/auth/session.ts plugs itself in here; this file must not import it (cycle). */
export function configureAuth(hooks: AuthHooks | null): void {
  auth = hooks;
}

function withToken(request: Request, token: string | null): Request {
  if (token) request.headers.set("Authorization", `Bearer ${token}`);
  return request;
}

/**
 * fetch() that adds the bearer token and, on a 401, refreshes once and repeats the request.
 * A custom fetch rather than an openapi-fetch middleware, because the retry needs a copy of the
 * request body made before it was sent.
 */
export async function authFetch(request: Request): Promise<Response> {
  if (!auth) return fetch(request);
  const token = auth.getAccessToken() ?? (await auth.refresh());
  const retry = request.clone();
  const response = await fetch(withToken(request, token));
  if (response.status !== 401 || !token) return response;
  const fresh = await auth.refresh();
  return fresh ? fetch(withToken(retry, fresh)) : response;
}

/** Typed API client. Paths, params, bodies and responses come from the generated schema. */
export const api = createClient<paths>({ baseUrl: env.apiBaseUrl, fetch: authFetch });

/** For calls made before login (login, register, refresh…): never adds or refreshes a token. */
export const publicApi = createClient<paths>({
  baseUrl: env.apiBaseUrl,
  fetch: (request) => fetch(request),
});

/** A non-2xx answer from the API, as an exception. */
export class ApiFailure extends Error {
  constructor(
    readonly status: number,
    readonly body: ApiError | undefined,
    readonly retryAfterMs: number | null = null,
  ) {
    super(body?.error?.message ?? `HTTP ${status}`);
    this.name = "ApiFailure";
  }
}

export function apiFailure(response: Response, body: unknown): ApiFailure {
  const seconds = Number(response.headers.get("Retry-After"));
  const isEnvelope = typeof body === "object" && body !== null && "error" in body;
  return new ApiFailure(
    response.status,
    isEnvelope ? (body as ApiError) : undefined,
    seconds > 0 ? seconds * 1000 : null,
  );
}

/** Unwraps an openapi-fetch result: the data, or an ApiFailure. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (!result.response.ok) throw apiFailure(result.response, result.error);
  return result.data as T;
}
