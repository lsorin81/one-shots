# Patch: Implement the missing Backlog cleanup trigger, GitHub helpers, and docs

## Metadata

adw_id: `54d77d4c`
review_change_request: `Issue #1: The implementation is entirely missing. The spec requires creating adws/adw_triggers/trigger_backlog_cleanup.py (uv single-file cron trigger with --once, --dry-run, --help and a schedule loop), adding fetch_project_items() and delete_project_item() to adws/adw_modules/github.py, and documenting the trigger and its five ADW_BACKLOG_* environment variables in adws/adw_triggers/README.md. None of these files were created or modified — the branch only adds the spec file. An untracked patch plan (specs/patch/patch-adw-54d77d4c-implement-backlog-cleanup-trigger.md) already describes this gap but was never executed, and all five validation commands in the spec fail because the trigger script does not exist. Resolution: Execute the spec's Step by Step Tasks (or the existing patch plan in specs/patch/): (1) add the Projects V2 helper functions to adws/adw_modules/github.py, (2) create adws/adw_triggers/trigger_backlog_cleanup.py mirroring trigger_cron.py's structure, (3) add the Backlog Cleanup Trigger section to adws/adw_triggers/README.md, then (4) run all five Validation Commands and confirm they exit as specified. Severity: blocker`

## Issue Summary

**Original Spec:** `specs/issue-4-adw-54d77d4c-sdlc_planner-cleanup-stale-backlog-tasks.md`
**Issue:** The branch contains only the plan/spec file — none of the implementation exists. `adws/adw_triggers/trigger_backlog_cleanup.py` was never created, `fetch_project_items()` / `delete_project_item()` were never added to `adws/adw_modules/github.py`, and `adws/adw_triggers/README.md` was never updated, so every validation command in the spec fails.
**Solution:** Execute the spec's Step by Step Tasks exactly as written: add the two Projects V2 helpers to `adws/adw_modules/github.py`, create the `trigger_backlog_cleanup.py` cron trigger mirroring `trigger_cron.py`'s structure, document the trigger and its five `ADW_BACKLOG_*` env vars in the triggers README, then run all five validation commands.

## Files to Modify

Use these files to implement the patch:

- `adws/adw_modules/github.py` — add `fetch_project_items()` and `delete_project_item()` (modify; helpers go ONLY here, not in the legacy top-level `adws/github.py`)
- `adws/adw_triggers/trigger_backlog_cleanup.py` — new uv single-file cron trigger script (create)
- `adws/adw_triggers/README.md` — add a "Backlog Cleanup Trigger" section (modify)

## Implementation Steps

IMPORTANT: Execute every step in order, top to bottom.

### Step 1: Add Projects V2 helpers to `adws/adw_modules/github.py`

- Add `fetch_project_items(owner: str, project_number: int) -> List[Dict]`:
  - Follow the existing `resolve_project_item_content()` pattern (`adws/adw_modules/github.py:93`): build a GraphQL query, run `gh api graphql -f query=... -F owner=... -F number=...` via `subprocess.run` with `env=get_github_env()`, parse JSON stdout.
  - Query `organization(login: $owner) { projectV2(number: $number) { items(first: 100, after: $cursor) { nodes { id createdAt type fieldValueByName(name: "Status") { ... on ProjectV2ItemFieldSingleSelectValue { name } } content { ... on Issue { number title } ... on DraftIssue { title } ... on PullRequest { number title } } } pageInfo { hasNextPage endCursor } } } }`.
  - Paginate: loop passing `after: $cursor` until `hasNextPage` is false, accumulating `nodes`.
  - If the `organization` lookup returns errors or a null project, retry the same query with `user(login: $owner)` so the script works whether `lsorin81` is an org or a user namespace.
  - On any failure (subprocess error, JSON error, both lookups null): print an ERROR to stderr and return `[]` — never raise.
- Add `delete_project_item(owner: str, project_number: int, item_id: str) -> bool`:
  - Run `gh project item-delete <project_number> --owner <owner> --id <item_id>` via subprocess with `env=get_github_env()`.
  - Return `True` on returncode 0; otherwise print stderr and return `False`.

### Step 2: Create `adws/adw_triggers/trigger_backlog_cleanup.py`

- Mirror `adws/adw_triggers/trigger_cron.py`: `#!/usr/bin/env uv run` shebang, `# /// script` block with `requires-python = ">=3.12"` and dependencies `schedule`, `python-dotenv`, `pydantic`; module docstring; `sys.path.insert(0, str(Path(__file__).parent.parent))` then `from adw_modules.github import fetch_project_items, delete_project_item`; `load_dotenv()`; `signal_handler` for SIGINT/SIGTERM with a `shutdown_requested` flag.
- Env-var configuration constants:
  - `ADW_BACKLOG_CLEANUP_OWNER` (default `"lsorin81"`)
  - `ADW_BACKLOG_CLEANUP_PROJECT` (required — exit non-zero with a clear ERROR at startup if unset/empty/non-numeric)
  - `ADW_BACKLOG_CLEANUP_COLUMN` (default `"Backlog"`, normalized with `.strip().lower()` for case-insensitive comparison)
  - `ADW_BACKLOG_MAX_AGE_DAYS` (default `7`)
  - `ADW_BACKLOG_CLEANUP_INTERVAL_HOURS` (default `24`)
- Implement `cleanup_stale_backlog_items(dry_run: bool) -> None`:
  - Fetch items; keep those whose Status name (normalized) equals the configured column.
  - Parse `createdAt` with `datetime.fromisoformat(created_at.replace("Z", "+00:00"))`; item is stale when older than `datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)`. Log a WARNING and skip items with missing/unparseable `createdAt`.
  - For each stale item print an INFO line (title, issue number if any, age in days); call `delete_project_item()` unless `dry_run`; count and report successes/failures at cycle end.
  - Wrap the whole cycle in try/except with `traceback.print_exc()` (mirroring `check_and_process_issues()` in `trigger_cron.py`) so one bad cycle never kills the scheduler.
- `__main__` CLI handling:
  - `--help`/`-h`: print docstring, usage, and the five env vars; exit 0. The required-project guard must NOT fire before `--help`.
  - `--once`: validate config, run one cycle, exit 0.
  - `--dry-run`: combinable with `--once` or loop mode; forces log-only behavior.
  - Default: immediate cycle, then `schedule.every(INTERVAL_HOURS).hours.do(...)` inside the graceful-shutdown `while not shutdown_requested` loop.

### Step 3: Document the trigger in `adws/adw_triggers/README.md`

- Add a "Backlog Cleanup Trigger" section: purpose (deletes project items stuck in the Backlog column longer than `ADW_BACKLOG_MAX_AGE_DAYS` days), run commands (`uv run adw_triggers/trigger_backlog_cleanup.py`, `--once`, `--dry-run`, example crontab line), a table/list of the five `ADW_BACKLOG_*` env vars with defaults, and the token requirement (GITHUB_PAT needs the `project` scope — classic PAT `project` scope or fine-grained "Projects" read/write).
- Note explicitly: deletion removes only the card from the board — underlying issues are never closed or deleted; Draft Issue cards are deleted entirely.

### Step 4: Run all validation commands

- Execute every command in `Validation` below and confirm each exits as specified; fix any failure before finishing.

## Validation

Execute every command to validate the patch is complete with zero regressions.

- `cd adws && uv run python -m py_compile adw_modules/github.py adw_triggers/trigger_backlog_cleanup.py adw_triggers/trigger_cron.py adw_triggers/trigger_webhook.py` — all touched/importing modules compile (exit 0)
- `cd adws && uv run adw_triggers/trigger_backlog_cleanup.py --help` — script boots under uv and prints usage (exit 0)
- `cd adws && ADW_BACKLOG_CLEANUP_PROJECT= uv run adw_triggers/trigger_backlog_cleanup.py --once --dry-run; test $? -ne 0` — missing project number is rejected with a clear error (non-zero exit from the script, so the `test` exits 0)
- `cd adws && ADW_BACKLOG_CLEANUP_PROJECT=1 uv run adw_triggers/trigger_backlog_cleanup.py --once --dry-run` — full dry-run cycle exits 0 without deleting anything (a clean ERROR + empty result is acceptable if the project/token is unavailable)
- `cd adws && uv run adw_triggers/trigger_webhook.py --help 2>/dev/null; uv run python -c "import sys; sys.path.insert(0, '.'); from adw_modules.github import fetch_project_items, delete_project_item; print('imports ok')"` — new helpers import cleanly and existing triggers are unaffected

## Patch Scope

**Lines of code to change:** ~250 (two helpers ~90 lines, trigger script ~140 lines, README section ~25 lines)
**Risk level:** low
**Testing required:** The five validation commands above (compile check, uv boot/help, config guard, dry-run cycle, import check). No app tests apply — `apps/` is empty in this worktree and the change is confined to `adws/` tooling.
