"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

type Task = {
  id: string;
  title: string;
  repo: string;
  number: number;
  ageDays: number;
  deleted: boolean;
};

type LogEntry = {
  id: number;
  time: string;
  text: string;
  kind: "info" | "delete" | "done" | "dry";
};

const SEED_TASKS: Omit<Task, "deleted">[] = [
  { id: "t1", title: "Add dark mode to settings page", repo: "twenty-calendar", number: 214, ageDays: 21 },
  { id: "t2", title: "Investigate flaky e2e login test", repo: "adw-runner", number: 87, ageDays: 15 },
  { id: "t3", title: "Upgrade Next.js across one-shot apps", repo: "one-shots", number: 132, ageDays: 12 },
  { id: "t4", title: "Write onboarding docs for new repos", repo: "org-docs", number: 41, ageDays: 10 },
  { id: "t5", title: "Spike: move CI to merge queue", repo: "adw-runner", number: 90, ageDays: 8 },
  { id: "t6", title: "Refactor webhook retry logic", repo: "task-sync", number: 55, ageDays: 6 },
  { id: "t7", title: "Fix timezone bug in event list", repo: "twenty-calendar", number: 221, ageDays: 5 },
  { id: "t8", title: "Add rate-limit headers to API", repo: "task-sync", number: 58, ageDays: 3 },
  { id: "t9", title: "Polish empty states on dashboard", repo: "one-shots", number: 140, ageDays: 2 },
  { id: "t10", title: "Bump ESLint config to v9", repo: "org-docs", number: 44, ageDays: 1 },
];

const CRON_EXPRESSION = "0 3 * * *";
const AGE_SCALE_DAYS = 30;

function nextRunDate(from: Date): Date {
  const next = new Date(
    Date.UTC(from.getUTCFullYear(), from.getUTCMonth(), from.getUTCDate(), 3, 0, 0)
  );
  if (next <= from) next.setUTCDate(next.getUTCDate() + 1);
  return next;
}

function formatCountdown(ms: number): string {
  const totalMinutes = Math.max(0, Math.floor(ms / 60000));
  const hours = Math.floor(totalMinutes / 60);
  const minutes = totalMinutes % 60;
  return hours > 0 ? `in ${hours}h ${minutes}m` : `in ${minutes}m`;
}

function StatTile({
  label,
  value,
  detail,
  emphasis = false,
}: {
  label: string;
  value: string;
  detail?: string;
  emphasis?: boolean;
}) {
  return (
    <div className="rounded-xl border border-edge bg-surface p-4 sm:p-5">
      <p className="text-sm text-ink-secondary">{label}</p>
      <p
        className={`mt-1 font-semibold tracking-tight ${
          emphasis ? "text-4xl sm:text-5xl" : "text-2xl sm:text-3xl"
        }`}
      >
        {value}
      </p>
      {detail ? <p className="mt-1 text-xs text-ink-muted">{detail}</p> : null}
    </div>
  );
}

function AgeMeter({ ageDays, thresholdDays }: { ageDays: number; thresholdDays: number }) {
  const pct = Math.min(100, Math.round((ageDays / AGE_SCALE_DAYS) * 100));
  const stale = ageDays >= thresholdDays;
  const aging = !stale && ageDays >= thresholdDays * 0.7;
  const fill = stale ? "bg-critical" : aging ? "bg-warning" : "bg-accent";
  const track = stale ? "bg-critical/15" : aging ? "bg-warning/15" : "bg-accent-soft";
  return (
    <div
      className={`h-1.5 w-full overflow-hidden rounded-full ${track}`}
      role="img"
      aria-label={`Task age ${ageDays} of ${AGE_SCALE_DAYS} days shown`}
    >
      <div className={`h-full rounded-full ${fill}`} style={{ width: `${Math.max(pct, 4)}%` }} />
    </div>
  );
}

export default function Home() {
  const [tasks, setTasks] = useState<Task[]>(() =>
    SEED_TASKS.map((task) => ({ ...task, deleted: false }))
  );
  const [thresholdDays, setThresholdDays] = useState(7);
  const [dryRun, setDryRun] = useState(true);
  const [running, setRunning] = useState(false);
  const [log, setLog] = useState<LogEntry[]>([]);
  const [countdown, setCountdown] = useState<string | null>(null);
  const logId = useRef(0);
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);

  useEffect(() => {
    const tick = () => setCountdown(formatCountdown(nextRunDate(new Date()).getTime() - Date.now()));
    tick();
    const interval = setInterval(tick, 30_000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    const pending = timers.current;
    return () => pending.forEach(clearTimeout);
  }, []);

  const active = useMemo(() => tasks.filter((t) => !t.deleted), [tasks]);
  const stale = useMemo(
    () => active.filter((t) => t.ageDays >= thresholdDays),
    [active, thresholdDays]
  );
  const deletedCount = tasks.length - active.length;

  const appendLog = useCallback((text: string, kind: LogEntry["kind"]) => {
    logId.current += 1;
    const entry: LogEntry = {
      id: logId.current,
      time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
      text,
      kind,
    };
    setLog((prev) => [entry, ...prev].slice(0, 30));
  }, []);

  const schedule = useCallback((fn: () => void, delay: number) => {
    timers.current.push(setTimeout(fn, delay));
  }, []);

  const runCleanup = useCallback(() => {
    if (running) return;
    setRunning(true);
    const targets = stale;
    appendLog(
      `Cleanup started${dryRun ? " (dry run)" : ""} — scanning Backlog column in lsorin81…`,
      "info"
    );
    schedule(() => {
      appendLog(
        `Found ${targets.length} task${targets.length === 1 ? "" : "s"} older than ${thresholdDays} days.`,
        "info"
      );
    }, 700);
    if (dryRun) {
      schedule(() => {
        targets.forEach((t) =>
          appendLog(`Would delete ${t.repo}#${t.number} “${t.title}” (${t.ageDays}d old).`, "dry")
        );
        appendLog(
          targets.length === 0
            ? "Dry run complete — nothing to clean up."
            : `Dry run complete — ${targets.length} task${targets.length === 1 ? "" : "s"} would be deleted. Turn off dry run to apply.`,
          "done"
        );
        setRunning(false);
      }, 1400);
      return;
    }
    targets.forEach((t, i) => {
      schedule(() => {
        setTasks((prev) => prev.map((p) => (p.id === t.id ? { ...p, deleted: true } : p)));
        appendLog(`Deleted ${t.repo}#${t.number} “${t.title}” (${t.ageDays}d old).`, "delete");
      }, 1400 + i * 450);
    });
    schedule(() => {
      appendLog(
        targets.length === 0
          ? "Cleanup complete — Backlog is already tidy."
          : `Cleanup complete — removed ${targets.length} task${targets.length === 1 ? "" : "s"} from Backlog.`,
        "done"
      );
      setRunning(false);
    }, 1500 + targets.length * 450);
  }, [running, stale, dryRun, thresholdDays, appendLog, schedule]);

  const resetDemo = useCallback(() => {
    if (running) return;
    setTasks(SEED_TASKS.map((task) => ({ ...task, deleted: false })));
    appendLog("Demo data restored.", "info");
  }, [running, appendLog]);

  return (
    <div className="flex flex-1 flex-col">
      <header className="border-b border-hairline">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-5 sm:px-6">
          <div className="flex items-center gap-3">
            <span
              aria-hidden="true"
              className="flex size-9 items-center justify-center rounded-lg bg-accent text-lg font-semibold text-white"
            >
              ⌂
            </span>
            <div>
              <h1 className="text-lg font-semibold tracking-tight">Backlog Janitor</h1>
              <p className="text-xs text-ink-muted">
                Scheduled cleanup · <span className="font-mono">lsorin81</span> organization
              </p>
            </div>
          </div>
          <span className="ml-auto inline-flex items-center gap-1.5 rounded-full border border-edge bg-surface px-3 py-1 text-xs font-medium text-ink-secondary">
            <span aria-hidden="true" className="size-1.5 rounded-full bg-good" />
            Cron active
          </span>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        <section aria-label="Cleanup overview" className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
          <StatTile
            label="Stale tasks"
            value={String(stale.length)}
            detail={`older than ${thresholdDays} days`}
            emphasis
          />
          <StatTile label="Backlog tasks" value={String(active.length)} detail="in Backlog column" />
          <StatTile label="Deleted" value={String(deletedCount)} detail="this session" />
          <StatTile
            label="Next scheduled run"
            value={countdown ?? "—"}
            detail={`cron ${CRON_EXPRESSION} · daily 03:00 UTC`}
          />
        </section>

        <div className="mt-8 grid gap-6 lg:grid-cols-[1fr_320px]">
          <section aria-label="Backlog tasks" className="rounded-xl border border-edge bg-surface">
            <div className="flex flex-wrap items-center gap-3 border-b border-hairline px-4 py-3 sm:px-5">
              <h2 className="text-sm font-semibold">Backlog column</h2>
              <p className="text-xs text-ink-muted">
                Tasks at or past the age limit are removed on the next run.
              </p>
            </div>
            <ul className="divide-y divide-hairline">
              {tasks.map((task) => {
                const isStale = !task.deleted && task.ageDays >= thresholdDays;
                return (
                  <li
                    key={task.id}
                    className={`px-4 py-3 transition-opacity duration-500 sm:px-5 ${
                      task.deleted ? "opacity-40" : ""
                    }`}
                  >
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                      <p
                        className={`min-w-0 flex-1 truncate text-sm font-medium ${
                          task.deleted ? "line-through" : ""
                        }`}
                      >
                        {task.title}
                      </p>
                      {task.deleted ? (
                        <span className="inline-flex items-center gap-1 rounded-full border border-edge px-2 py-0.5 text-xs text-ink-muted">
                          <span aria-hidden="true">✕</span> Deleted
                        </span>
                      ) : isStale ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-critical/10 px-2 py-0.5 text-xs font-medium text-critical">
                          <span aria-hidden="true">⚠</span> Stale
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full border border-edge px-2 py-0.5 text-xs text-ink-secondary">
                          <span aria-hidden="true" className="text-good">✓</span> Fresh
                        </span>
                      )}
                    </div>
                    <div className="mt-1.5 flex items-center gap-3">
                      <p className="w-40 shrink-0 truncate font-mono text-xs text-ink-muted">
                        {task.repo}#{task.number}
                      </p>
                      <div className="flex-1">
                        <AgeMeter ageDays={task.ageDays} thresholdDays={thresholdDays} />
                      </div>
                      <p className="w-14 shrink-0 text-right text-xs tabular-nums text-ink-secondary">
                        {task.ageDays}d old
                      </p>
                    </div>
                  </li>
                );
              })}
            </ul>
          </section>

          <div className="flex flex-col gap-6">
            <section aria-label="Cleanup settings" className="rounded-xl border border-edge bg-surface p-4 sm:p-5">
              <h2 className="text-sm font-semibold">Cleanup job</h2>
              <dl className="mt-3 space-y-1.5 text-xs text-ink-secondary">
                <div className="flex justify-between gap-3">
                  <dt className="text-ink-muted">Schedule</dt>
                  <dd className="font-mono">{CRON_EXPRESSION} (daily 03:00 UTC)</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-ink-muted">Target</dt>
                  <dd>Backlog column · lsorin81</dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-ink-muted">Action</dt>
                  <dd>Delete tasks past the age limit</dd>
                </div>
              </dl>

              <div className="mt-4 border-t border-hairline pt-4">
                <label htmlFor="threshold" className="flex items-center justify-between text-sm">
                  <span>Age limit</span>
                  <span className="font-semibold tabular-nums">{thresholdDays} days</span>
                </label>
                <input
                  id="threshold"
                  type="range"
                  min={1}
                  max={30}
                  value={thresholdDays}
                  disabled={running}
                  onChange={(e) => setThresholdDays(Number(e.target.value))}
                  className="mt-2 w-full accent-accent"
                />
                <p className="mt-1 text-xs text-ink-muted">
                  Tasks older than this are deleted on each run.
                </p>
              </div>

              <div className="mt-4 flex items-center justify-between gap-3 border-t border-hairline pt-4">
                <label htmlFor="dry-run" className="text-sm">
                  Dry run
                  <span className="block text-xs text-ink-muted">Preview without deleting</span>
                </label>
                <button
                  id="dry-run"
                  type="button"
                  role="switch"
                  aria-checked={dryRun}
                  disabled={running}
                  onClick={() => setDryRun((v) => !v)}
                  className={`relative h-6 w-11 shrink-0 rounded-full transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
                    dryRun ? "bg-accent" : "bg-hairline"
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`absolute top-0.5 size-5 rounded-full bg-white shadow transition-[left] ${
                      dryRun ? "left-[22px]" : "left-0.5"
                    }`}
                  />
                </button>
              </div>

              <div className="mt-5 flex flex-col gap-2">
                <button
                  type="button"
                  onClick={runCleanup}
                  disabled={running}
                  className="inline-flex h-10 items-center justify-center rounded-lg bg-accent px-4 text-sm font-medium text-white transition-opacity hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {running ? "Running…" : dryRun ? "Run now (dry run)" : "Run cleanup now"}
                </button>
                <button
                  type="button"
                  onClick={resetDemo}
                  disabled={running || deletedCount === 0}
                  className="inline-flex h-9 items-center justify-center rounded-lg border border-edge px-4 text-sm text-ink-secondary transition-colors hover:bg-hairline/40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Restore demo data
                </button>
              </div>
            </section>

            <section aria-label="Activity log" className="rounded-xl border border-edge bg-surface p-4 sm:p-5">
              <h2 className="text-sm font-semibold">Activity</h2>
              <ul aria-live="polite" className="mt-3 space-y-2.5">
                {log.length === 0 ? (
                  <li className="text-xs text-ink-muted">
                    No runs yet this session. The cron fires daily at 03:00 UTC, or run it manually.
                  </li>
                ) : (
                  log.map((entry) => (
                    <li key={entry.id} className="flex gap-2 text-xs">
                      <span className="shrink-0 font-mono tabular-nums text-ink-muted">{entry.time}</span>
                      <span
                        className={
                          entry.kind === "delete"
                            ? "text-critical"
                            : entry.kind === "done"
                              ? "font-medium text-good-text"
                              : entry.kind === "dry"
                                ? "text-ink-secondary italic"
                                : "text-ink-secondary"
                        }
                      >
                        {entry.text}
                      </span>
                    </li>
                  ))
                )}
              </ul>
            </section>
          </div>
        </div>
      </main>

      <footer className="border-t border-hairline">
        <p className="mx-auto w-full max-w-6xl px-4 py-4 text-xs text-ink-muted sm:px-6">
          Demo interface — runs simulate the cron job against sample Backlog data. Wire the same
          rules to the GitHub Projects API to clean up the real board.
        </p>
      </footer>
    </div>
  );
}
