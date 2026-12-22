import { randomUUID } from "node:crypto";

import { expect, type APIRequestContext, type Page } from "@playwright/test";

import bn from "../../src/i18n/bn.json" with { type: "json" };

// These specs need the local stack (`make dev`): the API behind the preview proxy, and Mailpit.
const MAILPIT = process.env.MAILPIT_URL ?? "http://localhost:8025";
export const PASSWORD = "e2e-only-passphrase-42"; // for throwaway accounts on a local database

export const newEmail = () => `e2e-${randomUUID()}@example.com`;

/** The token from the newest email to this address. */
export async function tokenFromEmail(request: APIRequestContext, email: string): Promise<string> {
  let token = "";
  await expect(async () => {
    const list = (await (await request.get(`${MAILPIT}/api/v1/messages`)).json()) as {
      messages: { ID: string; To: { Address: string }[] }[];
    };
    const mail = list.messages.find((m) => m.To.some((to) => to.Address === email));
    expect(mail, "email arrived").toBeDefined();
    const body = (await (await request.get(`${MAILPIT}/api/v1/message/${mail!.ID}`)).json()) as {
      Text: string;
    };
    token = /token=([\w.~-]+)/.exec(body.Text)?.[1] ?? "";
    expect(token).not.toBe("");
  }).toPass({ timeout: 10_000 });
  return token;
}

/** A verified account with a profile, made through the API. Returns its access token. */
export async function createUser(request: APIRequestContext, email: string): Promise<string> {
  const post = async (path: string, data: object) => {
    const res = await request.post(`/api/v1${path}`, { data });
    expect(res.ok(), `${path}: ${res.status()}`).toBe(true);
    return res;
  };
  await post("/auth/register", { email, password: PASSWORD });
  await post("/auth/verify-email", { token: await tokenFromEmail(request, email) });
  const login = await post("/auth/login", { email, password: PASSWORD });
  const { access_token } = (await login.json()) as { access_token: string };
  const profile = await request.put("/api/v1/me/profile", {
    headers: { Authorization: `Bearer ${access_token}` },
    data: { full_name: "E2E", version: 0 },
  });
  expect(profile.ok(), `profile: ${profile.status()}`).toBe(true);
  return access_token;
}

export async function logIn(page: Page, email: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel(bn.auth.email).fill(email);
  await page.getByLabel(bn.auth.password).fill(PASSWORD);
  await page.getByRole("button", { name: bn.auth.login }).click();
  await expect(page).not.toHaveURL(/login/);
}

export interface ServerNote {
  id: string;
  title: string;
  body: string;
  version: number;
}

/** What the server holds, read past the app. */
export async function serverNotes(request: APIRequestContext, token: string, title: string) {
  const res = await request.get("/api/v1/sync/pull?cursor=0&limit=500", {
    headers: { Authorization: `Bearer ${token}` },
  });
  expect(res.ok()).toBe(true);
  const { changes } = (await res.json()) as { changes: { table: string; row: ServerNote }[] };
  return changes
    .filter((c) => c.table === "personal_notes")
    .map((c) => c.row)
    .filter((r) => r.title === title);
}
