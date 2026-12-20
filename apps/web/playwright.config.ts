import { defineConfig, devices } from "@playwright/test";

const baseURL = process.env.SKILLFORGE_E2E_WEB;
if (!baseURL) {
  throw new Error("SKILLFORGE_E2E_WEB is required. Run python3.13 scripts/dev/e2e.py from the repository root.");
}

export default defineConfig({
  testDir: "./e2e",
  timeout: 240_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL,
    trace: "off",
    screenshot: "off",
    video: "off",
    ...devices["Desktop Chrome"],
  },
});
