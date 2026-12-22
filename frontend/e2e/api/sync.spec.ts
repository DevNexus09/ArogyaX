import { expect, test, type Page } from "@playwright/test";

import bn from "../../src/i18n/bn.json" with { type: "json" };
import { createUser, logIn, newEmail, serverNotes } from "./helpers";

// Phase 3 Review Focus #4, against the real API. One account for the file: registration is
// limited to 5 per minute and login to 10.
const email = newEmail();
let token: string;
test.beforeAll(async ({ playwright, baseURL }) => {
  const request = await playwright.request.newContext({ baseURL });
  token = await createUser(request, email);
  await request.dispose();
});

const PUSH = "**/api/v1/sync/push";
const noteItem = (page: Page, title: string) =>
  page.getByRole("listitem").filter({ has: page.getByRole("link", { name: title }) });

async function fillNote(page: Page, title: string, body: string) {
  await page.getByLabel(bn.notes.noteTitle).fill(title);
  await page.getByLabel(bn.notes.body, { exact: true }).fill(body);
  await page.getByRole("button", { name: bn.common.save }).click();
}
async function createNote(page: Page, title: string, body: string) {
  await page.getByRole("link", { name: bn.nav.records }).click();
  await page.getByRole("main").getByRole("link", { name: bn.notes.open }).click();
  await page.getByRole("link", { name: bn.notes.new }).click();
  await fillNote(page, title, body);
}
async function syncNow(page: Page) {
  await page.getByRole("button", { name: new RegExp(`^${bn.sync.title}:`) }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: bn.sync.now }).click();
  await dialog.getByRole("button", { name: bn.common.close }).click();
}

test("1: a note made offline survives a reload and syncs when back online", async ({
  page,
  context,
  request,
}) => {
  await logIn(page, email);
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => undefined));
  await context.setOffline(true);
  await createNote(page, "offline note", "written without a network");
  await expect(noteItem(page, "offline note")).toContainText(bn.sync.status.pending);
  await page.reload();
  await expect(noteItem(page, "offline note")).toContainText(bn.sync.status.pending);
  expect(await serverNotes(request, token, "offline note")).toHaveLength(0);

  await context.setOffline(false);
  await expect(noteItem(page, "offline note")).toContainText(bn.sync.status.synced);
  expect(await serverNotes(request, token, "offline note")).toMatchObject([
    { body: "written without a network" },
  ]);
});

test("2: the same operation sent twice makes one row", async ({ page, request }) => {
  await logIn(page, email);
  let original: unknown; // only an intercepted request shows its body: ours is a stream
  await page.route(PUSH, async (route) => {
    original = route.request().postDataJSON();
    await route.continue();
  });
  await createNote(page, "replayed note", "once");
  await expect(noteItem(page, "replayed note")).toContainText(bn.sync.status.synced);

  const replay = await request.post("/api/v1/sync/push", {
    headers: { Authorization: `Bearer ${token}` },
    data: original as object,
  });
  const { results } = (await replay.json()) as { results: { status: string }[] };
  expect(results.map((r) => r.status)).toEqual(["duplicate"]);
  expect(await serverNotes(request, token, "replayed note")).toMatchObject([{ version: 1 }]);
});

test("3: two devices edit one note, the second resolves the conflict, both agree", async ({
  browser,
  request,
}) => {
  const phone = await (await browser.newContext()).newPage();
  const laptop = await (await browser.newContext()).newPage();
  await logIn(phone, email);
  await createNote(phone, "shared note", "start");
  await expect(noteItem(phone, "shared note")).toContainText(bn.sync.status.synced);
  await logIn(laptop, email);
  await laptop.goto("/records/notes");
  await expect(noteItem(laptop, "shared note")).toContainText("start");

  await laptop.context().setOffline(true);
  await laptop.getByRole("link", { name: "shared note" }).click();
  await fillNote(laptop, "shared note", "from the laptop");
  await phone.getByRole("link", { name: "shared note" }).click();
  await fillNote(phone, "shared note", "from the phone");
  await expect(noteItem(phone, "shared note")).toContainText(bn.sync.status.synced);

  await laptop.context().setOffline(false);
  await expect(noteItem(laptop, "shared note")).toContainText(bn.sync.status.failed);
  await laptop.goto("/conflicts");
  await expect(laptop.getByRole("cell", { name: "from the phone" })).toBeVisible();
  await laptop.getByRole("button", { name: bn.conflicts.keepMine }).click();
  await expect(laptop.getByText(bn.conflicts.none)).toBeVisible();
  await expect
    .poll(async () => (await serverNotes(request, token, "shared note")).map((n) => n.body))
    .toEqual(["from the laptop"]);

  await syncNow(phone);
  await expect(noteItem(phone, "shared note")).toContainText("from the laptop");
  await phone.context().close();
  await laptop.context().close();
});

test("4: closing the page mid-push loses nothing and duplicates nothing", async ({
  page,
  context,
  request,
}) => {
  await logIn(page, email);
  let reached: () => void;
  const serverHasIt = new Promise<void>((resolve) => (reached = resolve));
  await context.route(PUSH, async (route) => {
    await route.fetch(); // the server applies it …
    reached();
    await route.abort(); // … but the answer never arrives
  });
  await createNote(page, "interrupted note", "still here");
  await serverHasIt;
  await page.close();
  await context.unroute(PUSH);

  const reopened = await context.newPage();
  await reopened.goto("/records/notes");
  await expect(noteItem(reopened, "interrupted note")).toContainText(bn.sync.status.synced);
  expect(await serverNotes(request, token, "interrupted note")).toMatchObject([
    { body: "still here", version: 1 },
  ]);
});
