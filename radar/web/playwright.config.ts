import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.spec.ts",
  outputDir: process.env.PLAYWRIGHT_OUTPUT_DIR ?? "./test-results",
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? "line" : "list",
  use: {
    baseURL: process.env.GHOSTSHIP_E2E_URL ?? "http://localhost:64057",
    browserName: "chromium",
    headless: true,
    trace: "retain-on-failure",
  },
});
