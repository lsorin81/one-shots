# Setup Routing System

> Bring the full GitHub webhook routing system online: router → ngrok tunnel → per-project ADW triggers → GitHub webhooks. Run this from the `github-router` repo. Verify each step before moving to the next, and report a final status summary.

## 1. Check prerequisites

```bash
for c in node npm uv gh ngrok claude; do command -v $c >/dev/null || echo "$c MISSING"; done
gh auth status
```

All must be installed and `gh` must be logged in as `lsorin81`. Stop and report if anything is missing.

## 2. Install router dependencies

```bash
cd apps/webhook-router && npm install
```

## 3. Verify project directories and ports

Read `apps/webhook-router/router.config.json` to get the repo → port map. For each route, the local project folder on `~/Desktop` must:

- exist (folder name usually matches the repo name, e.g. `revson-data`, `protecht-addin` — NOT old names like `revson` or `ProtechtAddin`)
- contain `adws/` (if missing, run `./sync.sh` from this repo to push the tooling)
- have a `.env` with `PORT=<port>` matching its route in `router.config.json`

```bash
for d in ~/Desktop/<each-project>; do grep "^PORT" "$d/.env"; done
```

**Gotcha:** a project with no `PORT` in `.env` starts its trigger on a random port and silently never receives forwarded events. Add the correct `PORT=` line if missing.

Projects listed in `sync.sh` / `launch-projects.sh` that don't exist locally are fine — they're skipped — but report them so the user knows.

## 4. Start the webhook router

```bash
cd apps/webhook-router && npm start   # run in background
curl -s http://localhost:8001/health  # must return status ok + all routes
```

## 5. Start ngrok

```bash
ngrok http 8001 --log=stdout          # run in background
curl -s http://localhost:4040/api/tunnels  # extract public_url
```

The account has a reserved static domain (`unrequested-squirtingly-petrina.ngrok-free.dev`), so the URL should be stable across restarts. Verify the tunnel end-to-end:

```bash
curl -s https://<public-url>/health   # must return the same router health JSON
```

## 6. Verify GitHub webhooks

For every repo in `router.config.json`:

```bash
gh api repos/lsorin81/<repo>/hooks --jq '.[] | {id, url: .config.url, events, active}'
```

Each repo needs an active hook with `url = https://<public-url>/gh-webhook`. If the ngrok URL changed, update the hook; if a hook is missing, create it:

```bash
gh api repos/lsorin81/<repo>/hooks -f name=web -F active=true -f "events[]=issues" \
  -f config[url]="https://<public-url>/gh-webhook" -f config[content_type]=json
```

**Gotcha:** webhook creation may be blocked by the permission classifier — if so, give the user the exact command to run themselves. Note: hooks subscribe only to `issues` events; workflow keywords in issue *comments* won't trigger via webhook (the cron trigger covers those).

## 7. Launch project triggers

```bash
./launch-projects.sh   # opens a Terminal window per project running trigger_webhook.py
```

Then verify every expected port is listening:

```bash
lsof -nP -iTCP:8002 -iTCP:8003 -iTCP:8004 -iTCP:8005 -iTCP:8006 -iTCP:8007 -sTCP:LISTEN
```

Only ports for locally-existing projects will be up; that's expected.

## 8. Report

Summarize: what's running (router, tunnel URL, which triggers on which ports), what was fixed, and anything skipped (missing folders, blocked webhook creation). Suggest a smoke test: create a GitHub issue on a live repo with a workflow keyword (e.g. `adw_plan_iso`) in the body.
