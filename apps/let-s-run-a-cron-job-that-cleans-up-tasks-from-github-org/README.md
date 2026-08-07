# Backlog Janitor

A control panel for a scheduled cleanup job that keeps the **Backlog** column of the
`lsorin81` GitHub organization tidy: any task older than the configured age limit
(default **7 days**) is deleted on each run of a daily cron (`0 3 * * *`, 03:00 UTC).

## What it does

- **Stat overview** — stale-task count, total Backlog tasks, tasks deleted this
  session, and a live countdown to the next scheduled run.
- **Backlog list** — each task shows its repo, age meter, and a Fresh / Stale badge;
  stale tasks are the ones the next run will remove.
- **Configurable rules** — adjust the age limit (1–30 days) and toggle **dry run**
  to preview deletions without applying them.
- **Run now** — triggers the cleanup immediately; deletions stream into the
  activity log, and demo data can be restored afterwards.

This one-shot ships as a frontend demo: runs simulate the cron against sample
Backlog data. Point the same rules at the GitHub Projects API (with an org token)
to clean up the real board.

## Run locally

```bash
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).
