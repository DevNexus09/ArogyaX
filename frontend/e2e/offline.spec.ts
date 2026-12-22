import { expect, test } from "@playwright/test";

import bn from "../src/i18n/bn.json" with { type: "json" };

test("the app shell opens without a network after one visit", async ({ page, context }) => {
  await page.goto("/");
  // `ready` resolves when the worker is active, and by then the precache is complete.
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => undefined));
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(bn.app.name);
  await expect(page.getByText(bn.network.offline, { exact: true })).toBeVisible();
  await page.goto("/more"); // a deep link is served from the cached shell too
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(bn.nav.more);
});

test("the manifest makes the app installable", async ({ page, request }) => {
  await page.goto("/");
  const href = await page.locator('link[rel="manifest"]').getAttribute("href");
  const manifest = (await (await request.get(href!)).json()) as {
    display: string;
    start_url: string;
    icons: { src: string; sizes: string }[];
  };
  expect(manifest).toMatchObject({ display: "standalone", start_url: "/" });
  expect(manifest.icons.map((i) => i.sizes)).toEqual(
    expect.arrayContaining(["192x192", "512x512"]),
  );
  for (const icon of manifest.icons) {
    const res = await request.get(`/${icon.src}`);
    expect(res.headers()["content-type"]).toBe("image/png");
  }
});
