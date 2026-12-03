# Chore: Delete Stale Tasks from Backlog

## Metadata

issue_number: `2`
adw_id: `d09a1223`
issue_json: `{"number":2,"title":"Delete Stale Tasks from Backlog","body":"/adw_sdlc_ZTE_iso \n\nwe should have a cron job or something that checks if tasks in Backlog column in lsorin81 github organization are older then a week and delete them"}`

## Chore Description

Create a cron-style job that periodically scans the GitHub Projects V2 boards of the `lsorin81` GitHub organization, finds project items sitting in the **Backlog** status column that are older than one week, and deletes them from the project board.

Concretely:

- Query all Projects V2 boards owned by the `lsorin81` organization via the GitHub GraphQL API (using the `gh` CLI, consistent with all existing GitHub operations in this codebase).
- For each project, iterate all items (with pagination) and read each item's `Status` single-select field value and its `createdAt` timestamp.
- Any item whose status is `Backlog` (case-insensitive) and whose `createdAt` is more than 7 days in the past gets deleted from the project via the `deleteProjectV2Item` GraphQL mutation.
- The job runs on a schedule (same pattern as the existing `adws/adw_triggers/trigger_cron.py` polling script, which uses the `schedule` library), and also supports one-shot execution (`--once`) so it can be driven by a system crontab, plus a `--dry-run` mode that only reports what would be deleted.

Note: deleting a Projects V2 item removes the card from the board; it does **not** delete or close the underlying issue. That is the correct, safe interpretation of "delete them" for board hygiene. The script logs the underlying issue number/title for each deleted card so nothing is silently lost.

## Relevant Files

Use these files to resolve the chore:

- `adws/adw_triggers/trigger_cron.py` — Existing cron-style trigger; the reference pattern for the new script: uv single-file script header, `schedule` library polling loop, signal-based graceful shutdown, `--help` handling, and logging style. Model the new script on this file.
- `adws/adw_modules/github.py` — Central GitHub operations module. Already contains `get_github_env()` (GITHUB_PAT → `GH_TOKEN` env for `gh`), and `resolve_project_item_content()` showing the established pattern for running GraphQL queries via `gh api graphql`. Add the new Projects V2 helper functions here so they are reusable.
- `adws/adw_triggers/trigger_project_webhook.py` — Existing Projects V2 integration (webhook side). Useful reference for how Status field values are normalized (lowercase/strip comparison) and how project items relate to issues.
- `adws/adw_triggers/README.md` — Documents the trigger scripts; add a short section documenting the new backlog cleanup cron.
- `.env` — Holds `GITHUB_PAT`; the new script loads it via `python-dotenv` like the other triggers. The PAT must have the `project` scope (read/write) for Projects V2 queries and the delete mutation.

### New Files

- `adws/adw_triggers/trigger_cron_backlog_cleanup.py` — The new cron job script (astral uv single-file script). Scans `lsorin81` org projects and deletes stale Backlog items.

## Step by Step Tasks

IMPORTANT: Execute every step in order, top to bottom.

### 1. Add Projects V2 helper functions to `adws/adw_modules/github.py`

Add three functions, following the exact style of the existing `resolve_project_item_content()` (subprocess `gh api graphql`, `env=get_github_env()`, return `None`/empty on failure, print errors to stderr — never raise for API failures):

- `fetch_org_projects(org: str) -> List[Dict]` — GraphQL query:
  ```graphql
  query($org: String!) {
    organization(login: $org) {
      projectsV2(first: 20) {
        nodes { id title number closed }
      }
    }
  }
  ```
  Return the list of open (not `closed`) project nodes as dicts with `id`, `title`, `number`. Return `[]` on error.

- `fetch_project_items(project_id: str) -> List[Dict]` — GraphQL query with cursor pagination (loop until `pageInfo.hasNextPage` is false):
  ```graphql
  query($projectId: ID!, $cursor: String) {
    node(id: $projectId) {
      ... on ProjectV2 {
        items(first: 100, after: $cursor) {
          pageInfo { hasNextPage endCursor }
          nodes {
            id
            createdAt
            fieldValueByName(name: "Status") {
              ... on ProjectV2ItemFieldSingleSelectValue { name }
            }
            content {
              ... on Issue { number title }
              ... on PullRequest { number title }
              ... on DraftIssue { title }
            }
          }
        }
      }
    }
  }
  ```
  Return a flat list of dicts: `{"item_id", "created_at", "status", "number", "title"}` where `status` is the resolved Status name or `""` when unset. Note: when passing an optional `$cursor`, omit the `-f cursor=...` flag entirely on the first page (GraphQL treats it as null).

- `delete_project_item(project_id: str, item_id: str) -> bool` — GraphQL mutation:
  ```graphql
  mutation($projectId: ID!, $itemId: ID!) {
    deleteProjectV2Item(input: {projectId: $projectId, itemId: $itemId}) {
      deletedItemId
    }
  }
  ```
  Return `True` on success, `False` on failure (log stderr).

### 2. Create `adws/adw_triggers/trigger_cron_backlog_cleanup.py`

- Start from the structure of `adws/adw_triggers/trigger_cron.py`: uv script header with `# /// script` block, dependencies `["schedule", "python-dotenv", "pydantic"]`, module docstring, `load_dotenv()`, signal handlers for SIGINT/SIGTERM, graceful-shutdown flag, `schedule`-driven main loop.
- Add `sys.path.insert(0, ...)` to the parent `adws` directory and import the new helpers from `adw_modules.github` (same import pattern as `trigger_project_webhook.py`).
- Configuration via env vars with defaults:
  - `GITHUB_ORG` (default `"lsorin81"`)
  - `BACKLOG_STALE_DAYS` (default `7`)
  - `BACKLOG_STATUS_NAME` (default `"Backlog"`)
  - `BACKLOG_CLEANUP_INTERVAL_HOURS` (default `24`) — polling interval for daemon mode.
- Implement `cleanup_stale_backlog_items(dry_run: bool) -> None`:
  - Compute the cutoff as `datetime.now(timezone.utc) - timedelta(days=BACKLOG_STALE_DAYS)`.
  - For each org project from `fetch_org_projects(GITHUB_ORG)`, fetch items via `fetch_project_items(...)`.
  - Filter: `status.lower().strip() == BACKLOG_STATUS_NAME.lower()` and `createdAt` (parse the ISO-8601 `Z` timestamp with `datetime.fromisoformat(created_at.replace("Z", "+00:00"))`) older than the cutoff.
  - For each stale item: log project title, issue number/title, age in days; in dry-run mode print `DRY RUN: would delete ...`, otherwise call `delete_project_item(...)` and log success/failure.
  - Print a summary line per cycle: projects scanned, backlog items found, stale items deleted (or would-delete count in dry-run).
  - Wrap the whole cycle in try/except with traceback printing so one bad cycle never kills the daemon (same as `check_and_process_issues` in `trigger_cron.py`).
- CLI flags (parse from `sys.argv`, keeping the simple style of the existing triggers):
  - `--help` / `-h` — print docstring and usage, exit 0.
  - `--once` — run a single cleanup cycle and exit (for use from a system crontab).
  - `--dry-run` — report stale items without deleting (combinable with `--once`).
- Daemon mode (default): run one cycle immediately, then `schedule.every(BACKLOG_CLEANUP_INTERVAL_HOURS).hours.do(...)` with the same `while not shutdown_requested: schedule.run_pending(); time.sleep(1)` loop as `trigger_cron.py`.

### 3. Document the new trigger in `adws/adw_triggers/README.md`

- Add a "Backlog Cleanup Cron" section: what it does (deletes Projects V2 items in the Backlog column of the `lsorin81` org older than a week), how to run it (`uv run adw_triggers/trigger_cron_backlog_cleanup.py`, `--once`, `--dry-run`), the env vars listed above, the PAT `project` scope requirement, and an example system crontab line:
  `0 6 * * * cd /path/to/one-shots/adws && uv run adw_triggers/trigger_cron_backlog_cleanup.py --once`

### 4. Run the `Validation Commands`

- Execute every command in the `Validation Commands` section and fix anything that fails before finishing.

## Validation Commands

Execute every command to validate the chore is complete with zero regressions.

- `cd adws && uv run python -m py_compile adw_modules/github.py adw_triggers/trigger_cron_backlog_cleanup.py adw_triggers/trigger_project_webhook.py trigger_cron.py` — all touched/importing files still compile.
- `cd adws && uv run adw_triggers/trigger_cron_backlog_cleanup.py --help` — script runs, uv resolves its dependencies, usage prints, exit code 0.
- `cd adws && uv run adw_triggers/trigger_cron_backlog_cleanup.py --once --dry-run` — full end-to-end cycle against the real org with no mutations: lists org projects, scans items, reports what would be deleted, exits 0. (Requires `GITHUB_PAT` with `project` scope in `.env`; if the token lacks the scope the script must exit gracefully with a clear error message, not a traceback.)
- `cd adws && uv run python -c "from adw_modules.github import fetch_org_projects, fetch_project_items, delete_project_item; print('imports ok')"` — new helpers are importable without side effects.

## Notes

- **Deleting a project item ≠ deleting the issue.** `deleteProjectV2Item` only removes the card from the board. This is intentional — the underlying issues stay intact and the script logs each removed card's issue number/title so removals are auditable. Do not close or delete issues.
- **Age basis:** the item's `createdAt` (when the card was added to the project) is used, matching the issue's wording "tasks ... older than a week". Using the issue's own `createdAt` would wrongly delete freshly-triaged cards for old issues.
- **PAT scope:** Projects V2 GraphQL requires the `project` scope (classic PAT) or equivalent fine-grained org project permissions. The existing `GITHUB_PAT` may need this scope added; surface a clear error if queries return a scope/permission error.
- **No pydantic models needed:** the existing `resolve_project_item_content` returns plain dicts for GraphQL results; keep the new helpers consistent (plain dicts, no additions to `data_types.py`).
- **Status matching is case-insensitive** (`"backlog"`), consistent with how `trigger_project_webhook.py` normalizes status names — GitHub project columns are user-named and casing can vary.
- There is no lint/build toolchain configured for `adws/` (no ruff/pyproject at repo root, and `apps/` is empty in this worktree), so `py_compile` plus the runtime `--help`/`--dry-run` executions are the authoritative regression checks.
- The legacy `adws/trigger_cron.py` (repo-root copy of the trigger) is untouched; the new script lives in `adws/adw_triggers/` alongside the other triggers.
