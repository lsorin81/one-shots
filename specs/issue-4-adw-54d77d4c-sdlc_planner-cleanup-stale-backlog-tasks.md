# Chore: Cron job to clean up stale Backlog tasks from the lsorin81 GitHub org project

## Metadata

issue_number: `4`
adw_id: `54d77d4c`
issue_json: `{"number":4,"title":"Let's run a cron job that cleans up tasks from Github Org","body":"/adw_sdlc_ZTE_iso\n\nwe should have a cron job or something that checks if tasks in Backlog column in lsorin81 github organization are older then a week and delete them"}`

## Chore Description

Add a scheduled (cron-style) cleanup job that periodically inspects the GitHub Projects V2 board owned by the `lsorin81` organization, finds items sitting in the **Backlog** Status column that are **older than a week**, and **deletes** those project items from the board.

Requirements distilled from the issue:

- Runs on a schedule ("cron job or something") — the codebase already has a polling-trigger precedent (`adws/trigger_cron.py` uses the `schedule` library in a long-running loop), so follow that pattern rather than requiring a system crontab entry. Also support a `--once` mode so the script CAN be wired into a real crontab if desired.
- Targets the Projects V2 board in the `lsorin81` org (owner and project number must be configurable via environment variables — do not hardcode a project number).
- "Older than a week" is measured from the **project item's `createdAt`** (when the card was added to the board), with the 7-day threshold configurable.
- "Delete" means removing the project item from the board via `gh project item-delete` (for Draft Issues this deletes the draft entirely; for Issue-backed cards it removes the card but leaves the underlying issue untouched — do NOT close or delete underlying issues).
- Must be safe: support `--dry-run` to log what would be deleted without deleting, and log every deletion.

## Relevant Files

Use these files to resolve the chore:

- `adws/adw_modules/github.py` — Central GitHub operations module used by all trigger scripts. Already contains `get_github_env()` (GITHUB_PAT → GH_TOKEN env handling) and the Projects V2 GraphQL pattern (`resolve_project_item_content()` runs `gh api graphql` via subprocess). Add the new project-item listing and deletion helpers here so they are reusable.
- `adws/adw_triggers/trigger_cron.py` — Existing polling cron trigger (repo-level clone of `adws/trigger_cron.py`). Reference for the script style: uv single-file script header, `schedule` library loop, SIGINT/SIGTERM graceful shutdown, `load_dotenv()`, INFO/ERROR print logging. The new cleanup trigger must mirror this structure.
- `adws/adw_triggers/trigger_webhook.py` — Reference for how trigger scripts import from `adw_modules` (`sys.path.insert` of the parent dir) and how env-var configuration constants are declared and normalized (e.g. `ADW_BOOTSTRAP_COLUMN`).
- `adws/adw_triggers/README.md` — Documents trigger setup and environment variables; must be updated to document the new cleanup trigger and its env vars.
- `.env` — Local environment file (not committed). The new env vars are read via `load_dotenv()`; the plan only documents them in the README (do not commit secrets or local values).

### New Files

- `adws/adw_triggers/trigger_backlog_cleanup.py` — The new cron trigger script. uv single-file script (`#!/usr/bin/env -S uv run` with `schedule`, `python-dotenv`, `pydantic` inline dependencies) that on each cycle lists Backlog items, filters those older than the threshold, and deletes them. Supports `--once`, `--dry-run`, and `--help` flags.

## Step by Step Tasks

IMPORTANT: Execute every step in order, top to bottom.

### 1. Add Projects V2 helpers to `adws/adw_modules/github.py`

- Add `fetch_project_items(owner: str, project_number: int) -> List[Dict]`:
  - Use `gh api graphql` (same subprocess pattern and `get_github_env()` usage as `resolve_project_item_content()`) with a paginated query over `organization(login: $owner) { projectV2(number: $number) { items(first: 100, after: $cursor) { ... } } }`.
  - For each item select: `id`, `createdAt`, `type`, `fieldValueByName(name: "Status") { ... on ProjectV2ItemFieldSingleSelectValue { name } }`, and content title/number (`... on Issue { number title }`, `... on DraftIssue { title }`, `... on PullRequest { number title }`) for logging.
  - Handle pagination via `pageInfo { hasNextPage endCursor }` and loop until exhausted.
  - IMPORTANT: `projectV2` under `organization` fails if the owner is a user account. Query `organization` first and fall back to `user(login: $owner)` if the organization lookup returns errors/null, so the script works whether `lsorin81` is an org or a user namespace.
  - Return an empty list (with an ERROR print to stderr) on any failure — never raise out of the polling loop.
- Add `delete_project_item(owner: str, project_number: int, item_id: str) -> bool`:
  - Run `gh project item-delete <project_number> --owner <owner> --id <item_id>` via subprocess with `get_github_env()`.
  - Return `True` on returncode 0, otherwise print the stderr and return `False`.

### 2. Create `adws/adw_triggers/trigger_backlog_cleanup.py`

- Start from the structure of `adws/adw_triggers/trigger_cron.py`: uv script header (`# /// script` block with `schedule`, `python-dotenv`, `pydantic`), module docstring, `load_dotenv()`, signal handlers for graceful shutdown, `schedule` loop in `main()`.
- Import helpers the same way `trigger_webhook.py` does: `sys.path.insert(0, <parent dir>)` then `from adw_modules.github import fetch_project_items, delete_project_item`.
- Configuration constants read from env with sensible defaults:
  - `ADW_BACKLOG_CLEANUP_OWNER` (default: `"lsorin81"`) — org/user that owns the project.
  - `ADW_BACKLOG_CLEANUP_PROJECT` (required, no default — the Projects V2 project number; exit with a clear error message at startup if unset or non-numeric).
  - `ADW_BACKLOG_CLEANUP_COLUMN` (default: `"Backlog"`, compared case-insensitively after `.strip().lower()`, matching the `BOOTSTRAP_COLUMN` normalization style).
  - `ADW_BACKLOG_MAX_AGE_DAYS` (default: `7`).
  - `ADW_BACKLOG_CLEANUP_INTERVAL_HOURS` (default: `24`) — polling interval for the schedule loop.
- Implement `cleanup_stale_backlog_items(dry_run: bool) -> None`:
  - Fetch all project items; filter to items whose Status field name (normalized) equals the configured column.
  - Parse each item's `createdAt` (ISO 8601 with `Z` suffix — use `datetime.fromisoformat(created_at.replace("Z", "+00:00"))`) and compare against `datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)`. Skip items with missing/unparseable `createdAt` (log a WARNING).
  - For each stale item: print an INFO line identifying it (title, issue number if any, age in days), then call `delete_project_item()` unless `dry_run` is set. Count and report successes/failures at the end of the cycle.
  - Wrap the whole cycle body in try/except with traceback printing, mirroring `check_and_process_issues()` in `trigger_cron.py`, so one bad cycle never kills the scheduler.
- CLI handling in `__main__`:
  - `--help`/`-h`: print docstring, usage, and the environment variables, then exit 0 (same style as `trigger_cron.py`).
  - `--once`: run a single cleanup cycle and exit (this is the entry point for a real system crontab, e.g. `0 3 * * * cd <repo>/adws && uv run adw_triggers/trigger_backlog_cleanup.py --once`).
  - `--dry-run`: combinable with `--once` or the loop mode; forces log-only behavior.
  - Default (no flags): run an immediate cycle, then `schedule.every(INTERVAL_HOURS).hours.do(...)` inside the graceful-shutdown loop.

### 3. Document the new trigger in `adws/adw_triggers/README.md`

- Add a "Backlog Cleanup Trigger" section covering: purpose (delete project items stuck in the Backlog column for more than `ADW_BACKLOG_MAX_AGE_DAYS` days), how to run it (`uv run adw_triggers/trigger_backlog_cleanup.py`, plus `--once` / `--dry-run`), the five environment variables from Step 2, and the GITHUB_PAT scope requirement (the token needs the `project` scope — classic PAT `project` scope or fine-grained "Projects" read/write — for `gh project item-delete` and the ProjectsV2 GraphQL queries to work).
- Note explicitly that deletion removes the card from the board only; underlying issues are not closed or deleted, while draft cards are deleted entirely.

### 4. Run the `Validation Commands`

- Execute every command in the `Validation Commands` section and confirm each exits 0.

## Validation Commands

Execute every command to validate the chore is complete with zero regressions.

- `cd adws && uv run python -m py_compile adw_modules/github.py adw_triggers/trigger_backlog_cleanup.py adw_triggers/trigger_cron.py adw_triggers/trigger_webhook.py` — lint-level check: all touched/importing modules still compile with zero syntax errors.
- `cd adws && uv run adw_triggers/trigger_backlog_cleanup.py --help` — script boots under uv, dependencies resolve, and help/usage prints without error.
- `cd adws && ADW_BACKLOG_CLEANUP_PROJECT= uv run adw_triggers/trigger_backlog_cleanup.py --once --dry-run; test $? -ne 0` — missing required project number is rejected with a clear error (non-zero exit), proving the config guard works.
- `cd adws && ADW_BACKLOG_CLEANUP_PROJECT=1 uv run adw_triggers/trigger_backlog_cleanup.py --once --dry-run` — full single cycle in dry-run mode: fetches project items (or logs a clean ERROR and empty result if the project/token is unavailable) and exits 0 without deleting anything.
- `cd adws && uv run adw_triggers/trigger_webhook.py --help 2>/dev/null; uv run python -c "import sys; sys.path.insert(0, '.'); from adw_modules.github import fetch_project_items, delete_project_item; print('imports ok')"` — the new helpers import cleanly from `adw_modules.github` and existing trigger scripts are unaffected.

## Notes

- There is no app build for this chore — `apps/` is empty in this worktree and the change is confined to the ADW tooling (`adws/`), so "build" validation is the uv script boot + py_compile checks above.
- Both `adws/github.py` and `adws/adw_modules/github.py` exist; the trigger scripts import from `adw_modules`, so the new helpers belong ONLY in `adws/adw_modules/github.py`. Do not touch the legacy top-level `adws/github.py`.
- Age is measured from the project item's `createdAt` (when the card was added to the board), not the underlying issue's `createdAt` — a card for an old issue that was just added to Backlog should get its full week.
- `Date`-sensitive comparison must be timezone-aware (`datetime.now(timezone.utc)`) — GitHub returns UTC `Z`-suffixed timestamps and naive/aware comparison raises `TypeError`.
- `gh project item-delete` and the ProjectsV2 GraphQL API require a token with the `project` scope; the existing `GITHUB_PAT` may need that scope added. The script should surface `gh` stderr on failure so a missing scope is diagnosable from the logs.
- Deleting a project item whose content is an Issue only removes the card; deleting a Draft Issue card deletes the draft's content too. This matches the issue's intent ("delete them" = clean the Backlog column).
- `.claude/commands/conditional_docs.md` does not exist in this worktree, so no conditional documentation applies.
