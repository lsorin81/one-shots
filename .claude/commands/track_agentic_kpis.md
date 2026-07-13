# Track Agentic KPIs

Upsert ADW performance metrics to the Supabase `adw-runs` Edge Function. This command analyzes the current ADW run's metrics and sends them to the API. Summary KPIs (streaks, totals, averages) are computed automatically by a database view. Think hard about building this, these are key KPIs for the AI Developer Workflow (ADW) system. Use the python commands as suggestions and guides for how to calculate the values. Ultimately, do whatever python calculation you need to do to get the values.

## Variables

state_json: $ARGUMENTS
attempts_incrementing_adws: [`adw_plan_iso`, `adw_patch_iso`]

## API Configuration

- **Endpoint:** `https://oojerdydflvatabmogdl.supabase.co/functions/v1/adw-runs`
- **Anon Key:** Read from the `.env` file since it is not exported to the shell. Extract it with: `KPIS_ANON_KEY=$(grep '^KPIS_ANON_KEY=' .env | cut -d'=' -f2)`. If running from a worktree, use the worktree's `.env` file path.

## Instructions

### 1. Parse State Data

- Parse the provided state_json to extract:
  - adw_id
  - issue_number
  - issue_class
  - plan_file path
  - all_adws list (contains workflow names run)
  - pipeline_status (if missing, default to `"✅ success"` for backward compatibility)

### 2. Calculate Metrics

#### Get Current Date/Time

- Run `date +%Y-%m-%d` to get the run date

#### Calculate Attempts

IMPORTANT: Use Python to calculate the exact count value:

- Count occurrences of any of the adws in the attempts_incrementing_adws list in all_adws list
- Run: `python -c "all_adws = <list>; attempts = sum(1 for w in all_adws if any(adw in w for adw in attempts_incrementing_adws)); print(attempts)"`

#### Calculate Plan Size

- If plan_file exists in state, read the file
- Count total lines using: `wc -l <plan_file>`
- If file doesn't exist, use 0

#### Calculate Diff Statistics

- Run: `git diff origin/main --shortstat`
- Parse output to extract:
  - Files changed (integer)
  - Lines added (integer)
  - Lines removed (integer)

### 3. Upsert to Supabase

Send a POST request to the Edge Function with the calculated metrics. The API upserts on `adw_id` — new IDs create a row, existing IDs update the row.

```bash
KPIS_ANON_KEY=$(grep '^KPIS_ANON_KEY=' .env | cut -d'=' -f2)
curl -s -X POST \
  'https://oojerdydflvatabmogdl.supabase.co/functions/v1/adw-runs' \
  -H "Authorization: Bearer $KPIS_ANON_KEY" \
  -H 'Content-Type: application/json' \
  -d '{
    "adw_id": "<adw_id>",
    "run_date": "<YYYY-MM-DD>",
    "issue_number": <issue_number>,
    "issue_class": "<issue_class>",
    "attempts": <attempts>,
    "plan_size_lines": <plan_size>,
    "diff_added": <lines_added>,
    "diff_removed": <lines_removed>,
    "diff_files": <files_changed>,
    "status": "<pipeline_status>"
  }'
```

### 4. Verify

- Check the curl response for a 201 status with the upserted row
- If the response contains an error, log it and report the failure

## API Schema

### POST /adw-runs (upsert a run)

| Field             | Type    | Required | Description                              |
| ----------------- | ------- | -------- | ---------------------------------------- |
| `adw_id`          | string  | yes      | Unique ADW identifier                    |
| `run_date`        | string  | no       | Date (YYYY-MM-DD), defaults to today     |
| `issue_number`    | integer | no       | GitHub issue number                      |
| `issue_class`     | string  | no       | Issue classification                     |
| `attempts`        | integer | no       | Count of plan/patch attempts (default 0) |
| `plan_size_lines` | integer | no       | Lines in the plan file (default 0)       |
| `diff_added`      | integer | no       | Lines added in diff (default 0)          |
| `diff_removed`    | integer | no       | Lines removed in diff (default 0)        |
| `diff_files`      | integer | no       | Files changed in diff (default 0)        |
| `status`          | string  | no       | Pipeline status (default `"✅ success"`) |

### GET /adw-runs (list all runs)

Returns all runs ordered by `created_at` descending.

### GET /adw-runs?type=summary (aggregate KPIs)

Returns computed summary: `current_streak`, `longest_streak`, `total_plan_size`, `largest_plan_size`, `total_diff_size`, `largest_diff_size`, `average_presence`, `total_runs`, `computed_at`.

## Report

If **201**: Return "KPIs tracked for ADW run <adw_id> (status: <pipeline_status>, attempts: <attempts>, plan: <plan_size> lines, diff: +<added>/-<removed> across <files> files)"
If **error**: Return "Failed to track KPIs for ADW run <adw_id>: HTTP <status_code> - <error_message>"
