import { defineConfig, devices } from "@playwright/test";
import * as dotenv from "dotenv";

/**
 * Playwright config for the add-in UI E2E tests.
 *
 * The tests drive the app in standalone mock mode (`npm run dev-server:mock`)
 * at https://localhost:<port>/. Any host-specific globals run against mocked
 * data, so no external host is required.
 *
 * Port resolution mirrors webpack.config.js so the suite works inside ADW's
 * isolated worktrees: it reads DEV_SERVER_PORT from .ports.env, falling back to
 * 3001. Override the whole URL with E2E_BASE_URL if needed.
 */
const ports = dotenv.config({ path: ".ports.env" }).parsed || {};
const PORT = process.env.E2E_PORT || ports.DEV_SERVER_PORT || "3001";
const BASE_URL = process.env.E2E_BASE_URL || `https://localhost:${PORT}`;

export default defineConfig({
  testDir: "./e2e",
  // UI tests share one dev-server; run serially to keep them deterministic.
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  // JSON report is consumed by the ADW /test_e2e command; list is for humans.
  reporter: [["list"], ["json", { outputFile: "playwright-results.json" }]],
  use: {
    baseURL: BASE_URL,
    ignoreHTTPSErrors: true,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "npm run dev-server:mock",
    url: BASE_URL,
    ignoreHTTPSErrors: true,
    // Reuse a dev-server already running in the worktree instead of spawning a second.
    reuseExistingServer: true,
    timeout: 120_000,
  },
});
