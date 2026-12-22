import { expect, test } from "@playwright/test";

import bn from "../../src/i18n/bn.json" with { type: "json" };
import { logIn, newEmail, PASSWORD, tokenFromEmail } from "./helpers";

test("register, verify, log in, onboarding, and the profile shows the BMI", async ({
  page,
  request,
}) => {
  const email = newEmail();
  await page.goto("/register");
  await page.getByLabel(bn.auth.email).fill(email);
  await page.getByLabel(bn.auth.password, { exact: true }).fill(PASSWORD);
  await page.getByLabel(bn.auth.passwordRepeat).fill(PASSWORD);
  await page.getByRole("button", { name: bn.auth.register }).click();
  await expect(page.getByRole("heading", { name: bn.auth.checkEmail })).toBeVisible();

  await page.goto(`/verify-email?token=${await tokenFromEmail(request, email)}`);
  await expect(page.getByText(bn.auth.verified)).toBeVisible();

  await logIn(page, email);
  await expect(page.getByRole("heading", { name: bn.onboarding.profile })).toBeVisible();
  await page.getByLabel(bn.profile.full_name).fill("রহিমা");
  await page.getByLabel(bn.profile.height_cm).fill("160");
  await page.getByLabel(bn.profile.weight_kg).fill("80");
  await page.getByRole("button", { name: bn.common.next }).click();
  await expect(page.getByRole("heading", { name: bn.onboarding.consents })).toBeVisible();
  await page.getByRole("button", { name: bn.common.next }).click();
  await page.getByRole("main").getByRole("link", { name: bn.profile.title }).click();

  await expect(page.getByText(/31\.3|৩১\.৩/)).toBeVisible();
  await expect(page.getByText(bn.sync.status.synced)).toBeVisible();
});
