import { expect, test } from "@playwright/test";

import bn from "../src/i18n/bn.json" with { type: "json" };

test("home page loads and shows the app name in Bangla", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(bn.app.name);
  await expect(page.locator("html")).toHaveAttribute("lang", "bn");
});
