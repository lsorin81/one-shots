import { test, expect, Page } from "@playwright/test";

/**
 * Canonical example E2E test — copy this shape when writing new UI E2E tests.
 *
 * Key patterns demonstrated:
 *  - mockLicense(): intercept the Supabase license lookup so the test is
 *    hermetic (no network, no seeded data). Pass a `plan` to exercise
 *    plan-specific UI (e.g. "solo"/"starter" hide the language selector).
 *  - activate the license gate with the dev test key.
 *  - assert on stable selectors (#ids and [data-*] attributes), not text.
 *
 * Runs against the standalone mock taskpane (npm run dev-server:mock), which
 * Playwright starts automatically per playwright.config.ts.
 */

const TEST_LICENSE_KEY = "TEST-1234-5678-ABCD";

/** Intercept the Supabase license verification call and return a valid record. */
async function mockLicense(page: Page, plan = "team", region = "non_eu"): Promise<void> {
  await page.route("**/rest/v1/licenses**", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([
        {
          id: "e2e-test",
          license_key: TEST_LICENSE_KEY,
          status: "active",
          plan,
          region,
          email: "e2e@example.com",
          expires_at: null,
        },
      ]),
    })
  );
}

/** Open the taskpane and unlock it through the license gate. */
async function unlock(page: Page): Promise<void> {
  await page.goto("/taskpane.html");
  await expect(page.locator("#license-gate")).toBeVisible();
  await page.fill("#license-key-input", TEST_LICENSE_KEY);
  await page.click("#license-verify-btn");
  await expect(page.locator("#license-gate")).toBeHidden();
}

test.describe("Taskpane boot", () => {
  test("shows the license gate before activation", async ({ page }) => {
    await mockLicense(page);
    await page.goto("/taskpane.html");
    await expect(page.locator("#license-gate")).toBeVisible();
    await expect(page.locator("#license-key-input")).toBeVisible();
    await expect(page.locator("#app-header")).toBeHidden();
  });

  test("unlocks with the test license key and reveals the app", async ({ page }) => {
    await mockLicense(page);
    await unlock(page);
    await expect(page.locator("#app-header")).toBeVisible();
  });
});
