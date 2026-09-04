# ADW Webhook Trigger Setup

Receives GitHub issue events and triggers ADW workflows via a FastAPI server exposed through ngrok.

## Quick Start

The full startup order to get webhooks flowing:

1. **Start the router**: Run `rout` in terminal — starts the custom router that directs incoming traffic to the correct local project
2. **Start the ngrok tunnel**: Point ngrok at the router port:
   ```bash
   ngrok http --pooling-enabled <router-port>
   ```
3. **Start project webhook triggers**: In each project's directory, run `trig` to start its webhook trigger server

## 1. Environment Variables

```env
PORT=0                           # OS assigns a random available port
GITHUB_PAT=ghp_...               # GitHub personal access token
```

## 2. Start the Webhook Server

```bash
cd adws
uv run adw_triggers/trigger_webhook.py
```

The server starts and the OS assigns a random available port. Check the server output for the actual port number. Endpoints:

- `POST /gh-webhook` - webhook endpoint
- `GET /health` - health check

## 3. Expose with ngrok

Install ngrok from [ngrok.com/download](https://ngrok.com/download), then point ngrok to the port shown in the server output:

```bash
ngrok http --pooling-enabled <port>
```

Replace `<port>` with the actual port from the server output. Use `--pooling-enabled` to avoid the ngrok browser interstitial page (required for free accounts, otherwise GitHub webhook requests will fail). Copy the forwarding URL (e.g. `https://abcd1234.ngrok-free.app`).

> Tip: Use a stable domain with `ngrok http --url=your-domain.ngrok-free.app <port>` to avoid updating the webhook URL on every restart.

## 4. Configure GitHub Webhook

1. Go to your repo **Settings > Webhooks > Add webhook**
2. Set:
   - **Payload URL**: `https://abcd1234.ngrok-free.app/gh-webhook`
   - **Content type**: `application/json`
   - **Secret**: leave blank (or configure as needed)
   - **Events**: Select **Issues** and **Issue comments**
3. Click **Add webhook**

## 5. Triggering Workflows

Post a GitHub issue or comment containing an ADW workflow name (e.g. `adw_plan_iso`). The webhook will:

1. Detect the workflow keyword
2. Post a confirmation comment on the issue
3. Launch the workflow in the background
4. Return immediately (within GitHub's 10s timeout)

### Dependent Workflows

These workflows require an existing ADW ID from a previous run:

- `adw_build_iso`
- `adw_test_iso`
- `adw_review_iso`
- `adw_document_iso`
- `adw_ship_iso`

Include the ADW ID in your comment: `adw_build_iso adw-12345678`

## Troubleshooting

- **Webhook not received**: Check ngrok is running and the URL matches the GitHub webhook config
- **Health check**: Hit `GET /health` to run a system diagnostic

## Backlog Cleanup Trigger

Deletes project items stuck in the **Backlog** column of a GitHub Projects V2 board for more than `ADW_BACKLOG_MAX_AGE_DAYS` days (measured from when the card was added to the board).

Deletion removes the card from the board only — underlying issues are **not** closed or deleted. Draft cards, however, are deleted entirely.

### Running

```bash
cd adws
uv run adw_triggers/trigger_backlog_cleanup.py             # immediate cycle, then repeats on a schedule
uv run adw_triggers/trigger_backlog_cleanup.py --once      # single cycle and exit (for a system crontab)
uv run adw_triggers/trigger_backlog_cleanup.py --dry-run   # log what would be deleted without deleting
```

Crontab example (daily at 3am):

```cron
0 3 * * * cd <repo>/adws && uv run adw_triggers/trigger_backlog_cleanup.py --once
```

### Environment Variables

```env
ADW_BACKLOG_CLEANUP_PROJECT=1          # (Required) Projects V2 project number
ADW_BACKLOG_CLEANUP_OWNER=lsorin81     # Org/user that owns the project (default: lsorin81)
ADW_BACKLOG_CLEANUP_COLUMN=Backlog     # Status column to clean, case-insensitive (default: Backlog)
ADW_BACKLOG_MAX_AGE_DAYS=7             # Delete items older than this many days (default: 7)
ADW_BACKLOG_CLEANUP_INTERVAL_HOURS=24  # Hours between cleanup cycles (default: 24)
```

### Token Scope

`GITHUB_PAT` needs the `project` scope (classic PAT `project` scope, or fine-grained "Projects" read/write) for the ProjectsV2 GraphQL queries and `gh project item-delete` to work. The script surfaces `gh` stderr on failure, so a missing scope is diagnosable from the logs.
