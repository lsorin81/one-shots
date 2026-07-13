#!/usr/bin/env node
/**
 * Convert a Playwright JSON report into the ADW E2ETestResult array shape that
 * adw_test_iso.py expects:
 *   [{ test_name, status: "passed"|"failed"|"skipped", test_path, screenshots, error }]
 *
 * Usage: node scripts/playwright-to-adw.mjs [playwright-results.json]
 * Prints the JSON array to stdout.
 */
import { readFileSync } from "fs";

const reportPath = process.argv[2] || "playwright-results.json";

function mapStatus(spec) {
  // A spec is `ok` when its last attempt passed (or was an expected skip).
  const test = spec.tests?.[spec.tests.length - 1];
  const result = test?.results?.[test.results.length - 1];
  const status = result?.status; // passed | failed | timedOut | skipped | interrupted
  if (status === "skipped") return "skipped";
  return spec.ok ? "passed" : "failed";
}

function collect(spec) {
  const test = spec.tests?.[spec.tests.length - 1];
  const result = test?.results?.[test.results.length - 1] || {};
  const screenshots = (result.attachments || [])
    .filter((a) => a.name === "screenshot" && a.path)
    .map((a) => a.path);
  const error = (result.errors || [])
    .map((e) => (e.message || "").replace(/\[[0-9;]*m/g, "").trim())
    .filter(Boolean)
    .join("\n")
    .slice(0, 4000) || null;
  return { screenshots, error };
}

function walk(suite, out) {
  for (const spec of suite.specs || []) {
    const { screenshots, error } = collect(spec);
    out.push({
      test_name: spec.title,
      status: mapStatus(spec),
      test_path: spec.line ? `${spec.file}:${spec.line}` : spec.file || "",
      screenshots,
      error,
    });
  }
  for (const child of suite.suites || []) walk(child, out);
}

const report = JSON.parse(readFileSync(reportPath, "utf8"));
const out = [];
for (const suite of report.suites || []) walk(suite, out);
process.stdout.write(JSON.stringify(out, null, 2) + "\n");
