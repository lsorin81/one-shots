# E2E Test Runner

Run the executable E2E test suites and report a single combined JSON result set.

There are two suites:

1. **UI E2E (Playwright)** — `e2e/*.spec.ts`. Real browser tests that drive the
   taskpane in standalone mock mode. Playwright starts the dev-server itself
   (see `playwright.config.ts`).
2. **Service E2E (Jest)** — `src/services/__tests__/*.e2e.test.ts`. Call real
   classification/fallback APIs.

## Variables

adw_id: $ARGUMENT if provided, otherwise generate a random 8 character hex string
agent_name: $ARGUMENT if provided, otherwise use 'test_e2e'

## Instructions

### 1. Run the Playwright UI E2E suite

- From the working directory, run: `npx playwright test --reporter=json`
  - Playwright auto-detects the dev-server port from `.ports.env` (worktree
    isolation) via `playwright.config.ts`. Do not start a server yourself.
  - This writes `playwright-results.json`.
- Convert the report to the ADW result shape: `node scripts/playwright-to-adw.mjs playwright-results.json`
  - This prints a JSON array of `{ test_name, status, test_path, screenshots, error }`.
  - Capture this array.

### 2. Run the Jest service E2E suite

- Run: `npx jest --testPathPatterns='\.e2e\.test\.ts$' --json`
  - API keys are loaded from `.env` via dotenv (already handled in the test files).
  - If required API keys are missing, mark those suites as `"skipped"` with the
    reason in `error` rather than `"failed"`.
- Map each Jest test file to one entry: `test_name` = file basename without
  extension, `status` = passed/failed/skipped, `test_path` = the test file path,
  `screenshots` = [], `error` = failure output (or null).

### 3. Merge and report

- Concatenate the Playwright entries and the Jest entries into one array.
- If a suite genuinely could not run at all (e.g. browser failed to launch, dev
  server never came up), that is a hard error — report it clearly so the test
  phase fails rather than silently passing.

## Report

Return results as a single JSON array — one entry per test:

```json
[
  {
    "test_name": "unlocks with the test license key and reveals the app",
    "status": "passed",
    "test_path": "example.spec.ts:58",
    "screenshots": [],
    "error": null
  },
  {
    "test_name": "classification-gemini.e2e",
    "status": "passed",
    "test_path": "src/services/__tests__/classification-gemini.e2e.test.ts",
    "screenshots": [],
    "error": null
  }
]
```

- `status` must be one of `"passed"`, `"failed"`, `"skipped"`.
- Populate `test_path` for every entry — the resolver uses it to re-run a single
  failing test (`npx playwright test <test_path>` or `npx jest <test_path>`).
- Include `screenshots` paths for any failing Playwright test.
