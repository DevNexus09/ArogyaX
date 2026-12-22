import { defineConfig, devices } from "@playwright/test";

const PORT = 4173;
const channel = process.env.PW_CHANNEL;

export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: { baseURL: `http://localhost:${PORT}`, trace: "on-first-retry" },
  // "chromium" needs nothing but the build; "api" needs the local stack (make dev, make migrate).
  // PW_CHANNEL=chrome uses the installed Chrome instead of Playwright's own download.
  projects: [
    { name: "chromium", testIgnore: "api/**", use: { ...devices["Desktop Chrome"], channel } },
    { name: "api", testDir: "./e2e/api", use: { ...devices["Desktop Chrome"], channel } },
  ],
  webServer: {
    command: `pnpm build && pnpm preview --port ${PORT} --strictPort`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
