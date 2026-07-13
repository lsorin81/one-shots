# Resolve Failed E2E Test

Fix a specific failing E2E test using the provided failure details.

## Instructions

1. **Analyze the E2E Test Failure**
   - Review the JSON data in the `Test Failure Input`, paying attention to:
     - `test_name`: The name of the failing test
     - `test_path`: The path to the test file (you will need this for re-execution)
     - `error`: The specific error that occurred
     - `screenshots`: Any captured screenshots showing the failure state
   - Understand what the test is trying to validate from a user interaction perspective

2. **Understand Test Execution**
   - Read `.claude/commands/test_e2e.md` to understand how E2E tests are executed
   - Read the test file specified in the `test_path` field from the JSON
   - For Playwright UI tests (`e2e/*.spec.ts`), note the asserted selectors,
     route mocks, and what user behavior the test verifies
   - For Jest service tests (`src/services/__tests__/*.e2e.test.ts`), note the
     expected API behavior

3. **Reproduce the Failure**
   - IMPORTANT: Re-execute ONLY the specific failing test using its `test_path`:
     - Playwright: `npx playwright test <test_path>` (e.g. `npx playwright test e2e/foo.spec.ts:42`)
     - Jest: `npx jest <test_path>`
   - For Playwright failures, inspect the listed `screenshots` and, if needed,
     re-run with `--headed` or `--trace on` to observe browser behavior
   - Confirm you reproduce the exact failure and compare it with the JSON `error`

4. **Fix the Issue**
   - Based on your reproduction, identify the root cause
   - Make minimal, targeted changes to resolve only this E2E test failure
   - Distinguish a real product bug (fix the app code) from a brittle test
     (fix the spec). Consider common E2E issues:
     - Stale/incorrect selectors (`#id`, `[data-*]`)
     - Timing — prefer Playwright auto-waiting assertions over fixed sleeps
     - Missing/incorrect `page.route()` API mocks
     - UI layout or application logic changes
   - Ensure the fix aligns with what the test is meant to validate

5. **Validate the Fix**
   - Re-run the same test via its `test_path` to confirm it now passes
   - IMPORTANT: The test must complete successfully before considering it resolved
   - Do NOT run other tests or the full test suite
   - Focus only on fixing this specific E2E test

## Test Failure Input

$ARGUMENTS

## Report

Provide a concise summary of:
- Root cause identified (e.g., missing element, timing issue, incorrect selector)
- Specific fix applied
- Confirmation that the E2E test now passes after your fix