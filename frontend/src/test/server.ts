/** A small in-memory API for tests: auth plus the real push/pull rules for one user (design §7). */
import { http, HttpResponse, type HttpHandler } from "msw";
import { setupServer } from "msw/node";

import type { components } from "../api/schema";
import type { User } from "../db";

const API = "http://localhost:3000/api/v1";
type Op = components["schemas"]["SyncOp"];
interface ServerRow {
  id: string;
  version: number;
  updated_at: string;
  deleted_at: string | null;
  [field: string]: unknown;
}

export const PASSWORD = "correct-horse-battery-9";

export function makeUser(overrides: Partial<User> = {}): User {
  return {
    id: "0190aaaa-0000-7000-8000-000000000001",
    email: "rahima@example.com",
    role: "patient",
    status: "active",
    locale: "bn",
    full_name: null,
    bmdc_reg_no: null,
    email_verified_at: "2026-12-01T00:00:00Z",
    created_at: "2026-12-01T00:00:00Z",
    ...overrides,
  };
}

export class FakeApi {
  users = [makeUser()];
  rows = new Map<string, { table: string; row: ServerRow }>();
  log: { seq: number; table: string; id: string }[] = [];
  processed = new Map<string, number>();
  pushed: Op[][] = [];
  refreshCalls = 0;
  /** Set to false to make every bearer token look expired until the next refresh. */
  validTokens = new Set<string>();
  refreshToken = "";
  reject: ((op: Op) => string | null) | null = null;
  private n = 0;

  private issue(user: User) {
    const access = `access-${++this.n}`;
    this.validTokens = new Set([access]);
    this.refreshToken = `refresh-${this.n}`;
    return HttpResponse.json({
      access_token: access,
      refresh_token: this.refreshToken,
      token_type: "bearer",
      expires_in: 900,
      user,
    });
  }

  private authorized = (request: Request) =>
    this.validTokens.has((request.headers.get("Authorization") ?? "").replace("Bearer ", ""));

  /** A change made by "another device". */
  put(table: string, id: string, fields: object, deleted = false): ServerRow {
    const version = (this.rows.get(id)?.row.version ?? 0) + 1;
    const now = new Date().toISOString();
    const row = {
      ...this.rows.get(id)?.row,
      ...fields,
      id,
      version,
      updated_at: now,
      deleted_at: deleted ? now : null,
    };
    this.rows.set(id, { table, row });
    this.log.push({ seq: this.log.length + 1, table, id });
    return row;
  }

  private apply(op: Op) {
    const existing = this.rows.get(op.row_id)?.row;
    const base = { op_id: op.op_id };
    const done = this.processed.get(op.op_id);
    if (done !== undefined) return { ...base, status: "duplicate", version: done, row: existing };
    const reason = this.reject?.(op);
    if (reason) return { ...base, status: "rejected", reason };
    const twin =
      existing ??
      (op.table === "patient_profiles"
        ? [...this.rows.values()].find((r) => r.table === op.table)?.row
        : undefined);
    if (twin && (twin.id !== op.row_id || twin.version !== op.base_version)) {
      return { ...base, status: "conflict", row: twin };
    }
    if (!twin && op.base_version !== 0) return { ...base, status: "rejected", reason: "not_found" };
    const row = this.put(op.table, op.row_id, op.payload ?? {}, op.op === "delete");
    this.processed.set(op.op_id, row.version);
    return { ...base, status: "applied", version: row.version, row };
  }

  handlers: HttpHandler[] = [
    http.get(`${API}/health`, () => HttpResponse.json({ status: "ok", db: "ok", version: "t" })),
    http.post(`${API}/auth/login`, async ({ request }) => {
      const body = (await request.json()) as { email: string; password: string };
      const user = this.users.find((u) => u.email === body.email);
      if (!user || body.password !== PASSWORD) return envelope(401, "unauthorized", "Invalid");
      return this.issue(user);
    }),
    http.post(`${API}/auth/refresh`, async ({ request }) => {
      this.refreshCalls += 1;
      const body = (await request.json()) as { refresh_token: string };
      if (body.refresh_token !== this.refreshToken) return envelope(401, "unauthorized", "Invalid");
      return this.issue(this.users[0] as User);
    }),
    http.post(`${API}/auth/logout`, () => new HttpResponse(null, { status: 204 })),
    http.post(`${API}/sync/push`, async ({ request }) => {
      if (!this.authorized(request)) return envelope(401, "unauthorized", "Not authenticated");
      const { ops } = (await request.json()) as { ops: Op[] };
      this.pushed.push(ops);
      return HttpResponse.json({ results: ops.map((op) => this.apply(op)) });
    }),
    http.get(`${API}/sync/pull`, ({ request }) => {
      if (!this.authorized(request)) return envelope(401, "unauthorized", "Not authenticated");
      const query = new URL(request.url).searchParams;
      const cursor = Number(query.get("cursor"));
      const limit = Number(query.get("limit"));
      const log = this.log.filter((c) => c.seq > cursor);
      const page = log.slice(0, limit);
      const ids = [...new Set(page.map((c) => c.id))];
      return HttpResponse.json({
        changes: ids.map((id) => this.rows.get(id)),
        next_cursor: page.at(-1)?.seq ?? cursor,
        has_more: log.length > limit,
      });
    }),
    http.get(`${API}/sync/status`, () =>
      HttpResponse.json({ server_time: new Date().toISOString(), latest_seq: this.log.length }),
    ),
  ];
}

export function envelope(status: number, code: string, message: string, details: unknown = null) {
  return HttpResponse.json({ error: { code, message, details } }, { status });
}

export const server = setupServer();
export const url = (path: string) => `${API}${path}`;
export { http, HttpResponse };
