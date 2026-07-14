"use client";

import { useEffect, useMemo, useState } from "react";
import {
  type Appointment,
  CYCLE_SIZE,
  cycleFor,
  currentCycle,
  filledInCycle,
  formatWhen,
  fullNameFor,
  googleCalendarUrl,
  justCompletedCycle,
  labelFor,
  remainingInCycle,
  slotFor,
} from "./lib/twenty";

const STORAGE_KEY = "twenty-calendar:appointments:v1";
const DURATIONS = [30, 45, 60, 90, 120];

type Draft = { title: string; start: string; durationMinutes: number };

const emptyDraft: Draft = { title: "", start: "", durationMinutes: 60 };

/** datetime-local value (YYYY-MM-DDTHH:MM) for a Date, in local time. */
function toLocalInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

function seedAppointments(): Appointment[] {
  const now = Date.now();
  const hour = 60 * 60 * 1000;
  const day = 24 * hour;
  const samples = [
    { title: "Team standup", offset: 2 * hour, durationMinutes: 30 },
    { title: "Dentist checkup", offset: day + 3 * hour, durationMinutes: 45 },
    { title: "Gym session", offset: 2 * day + hour, durationMinutes: 60 },
  ];
  return samples.map((s, i) => ({
    id: `seed-${i}`,
    title: s.title,
    start: new Date(now + s.offset).toISOString(),
    durationMinutes: s.durationMinutes,
    createdAt: now + i,
  }));
}

type AppointmentWithMeta = Appointment & {
  index: number;
  slot: number;
  cycle: number;
  fullName: string;
};

export default function Home() {
  const [mounted, setMounted] = useState(false);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [draft, setDraft] = useState<Draft>(emptyDraft);
  const [error, setError] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState<Draft>(emptyDraft);

  // Load persisted state (public board is shared per-browser in this demo).
  useEffect(() => {
    setMounted(true);
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw) as Appointment[];
        if (Array.isArray(parsed)) setAppointments(parsed);
      } else {
        setAppointments(seedAppointments());
      }
    } catch {
      setAppointments(seedAppointments());
    }
    setDraft((d) => ({ ...d, start: toLocalInputValue(nextDefaultStart()) }));
  }, []);

  // Persist on every change.
  useEffect(() => {
    if (!mounted) return;
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(appointments));
    } catch {
      /* storage unavailable — keep working in memory */
    }
  }, [appointments, mounted]);

  const ordered = useMemo(
    () => [...appointments].sort((a, b) => a.createdAt - b.createdAt),
    [appointments],
  );

  const withMeta: AppointmentWithMeta[] = useMemo(
    () =>
      ordered.map((a, index) => ({
        ...a,
        index,
        slot: slotFor(index),
        cycle: cycleFor(index),
        fullName: fullNameFor(index, a.title),
      })),
    [ordered],
  );

  const count = appointments.length;
  const remaining = remainingInCycle(count);
  const filled = filledInCycle(count);
  const cycle = currentCycle(count);
  const nextLabel = labelFor(count);
  const completed = justCompletedCycle(count);

  function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    const title = draft.title.trim();
    if (!title) {
      setError("Give your appointment a name.");
      return;
    }
    if (!draft.start) {
      setError("Pick a date and time.");
      return;
    }
    const start = new Date(draft.start);
    if (Number.isNaN(start.getTime())) {
      setError("That date and time doesn't look right.");
      return;
    }
    const now = Date.now();
    setAppointments((prev) => [
      ...prev,
      {
        id:
          typeof crypto !== "undefined" && "randomUUID" in crypto
            ? crypto.randomUUID()
            : `a-${now}-${prev.length}`,
        title,
        start: start.toISOString(),
        durationMinutes: draft.durationMinutes,
        createdAt: now,
      },
    ]);
    setDraft({
      title: "",
      start: toLocalInputValue(nextDefaultStart()),
      durationMinutes: draft.durationMinutes,
    });
    setError(null);
  }

  function startEditing(item: AppointmentWithMeta) {
    setEditingId(item.id);
    setEditDraft({
      title: item.title,
      start: toLocalInputValue(new Date(item.start)),
      durationMinutes: item.durationMinutes,
    });
  }

  function saveEdit(id: string) {
    const title = editDraft.title.trim();
    const start = new Date(editDraft.start);
    if (!title || Number.isNaN(start.getTime())) return;
    setAppointments((prev) =>
      prev.map((a) =>
        a.id === id
          ? {
              ...a,
              title,
              start: start.toISOString(),
              durationMinutes: editDraft.durationMinutes,
            }
          : a,
      ),
    );
    setEditingId(null);
  }

  function remove(id: string) {
    setAppointments((prev) => prev.filter((a) => a.id !== id));
    if (editingId === id) setEditingId(null);
  }

  // Newest first for the list, but numbering stays tied to creation order.
  const display = [...withMeta].reverse();

  return (
    <div className="relative flex flex-1 flex-col">
      {/* Ambient background */}
      <div
        aria-hidden
        className="pointer-events-none fixed inset-0 -z-10 bg-[radial-gradient(60rem_60rem_at_70%_-10%,rgba(129,140,248,0.18),transparent),radial-gradient(50rem_50rem_at_10%_110%,rgba(244,114,182,0.12),transparent)]"
      />

      <Header
        mounted={mounted}
        remaining={remaining}
        filled={filled}
        cycle={cycle}
        nextLabel={nextLabel}
      />

      <main className="mx-auto w-full max-w-3xl flex-1 px-5 pb-24 sm:px-8">
        {completed && (
          <div
            role="status"
            className="mt-8 rounded-2xl border border-emerald-400/30 bg-emerald-400/10 px-5 py-4 text-sm text-emerald-200"
          >
            <span className="font-semibold">Cycle {cycle - 1} complete! </span>
            You filled all {CYCLE_SIZE} slots. The next appointment starts a
            fresh cycle at{" "}
            <span className="font-mono font-semibold">1/{CYCLE_SIZE}</span>.
          </div>
        )}

        <AddForm
          draft={draft}
          setDraft={setDraft}
          onSubmit={handleAdd}
          error={error}
          nextLabel={nextLabel}
        />

        <section aria-labelledby="appointments-heading" className="mt-12">
          <div className="flex items-baseline justify-between">
            <h2
              id="appointments-heading"
              className="text-lg font-semibold text-white"
            >
              Appointments
            </h2>
            <span className="text-sm text-white/50">
              {mounted ? count : "—"} total
            </span>
          </div>

          {!mounted ? (
            <p className="mt-6 text-sm text-white/40">Loading the board…</p>
          ) : display.length === 0 ? (
            <EmptyState />
          ) : (
            <ol className="mt-5 space-y-3">
              {display.map((item, i) => {
                const prev = display[i - 1];
                const showCycleDivider = !prev || prev.cycle !== item.cycle;
                return (
                  <li key={item.id}>
                    {showCycleDivider && display.length > 0 && (
                      <div className="mb-3 mt-6 flex items-center gap-3 first:mt-0">
                        <span className="text-xs font-medium uppercase tracking-wider text-white/40">
                          Cycle {item.cycle}
                        </span>
                        <span className="h-px flex-1 bg-white/10" />
                      </div>
                    )}
                    {editingId === item.id ? (
                      <EditRow
                        draft={editDraft}
                        setDraft={setEditDraft}
                        onSave={() => saveEdit(item.id)}
                        onCancel={() => setEditingId(null)}
                      />
                    ) : (
                      <AppointmentCard
                        item={item}
                        onEdit={() => startEditing(item)}
                        onDelete={() => remove(item.id)}
                      />
                    )}
                  </li>
                );
              })}
            </ol>
          )}
        </section>
      </main>

      <Footer />
    </div>
  );
}

function nextDefaultStart(): Date {
  const d = new Date();
  d.setHours(d.getHours() + 1, 0, 0, 0);
  return d;
}

function Header({
  mounted,
  remaining,
  filled,
  cycle,
  nextLabel,
}: {
  mounted: boolean;
  remaining: number;
  filled: number;
  cycle: number;
  nextLabel: string;
}) {
  return (
    <header className="sticky top-0 z-10 border-b border-white/10 bg-black/40 backdrop-blur-xl">
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-5 px-5 py-5 sm:flex-row sm:items-center sm:justify-between sm:px-8">
        <div className="flex items-center gap-4">
          <ProgressRing filled={mounted ? filled : 0} />
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-white">
              Twenty Calendar
            </h1>
            <p className="text-sm text-white/50">
              A rolling cycle of {CYCLE_SIZE} · Cycle {mounted ? cycle : "—"}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-6">
          <div className="text-right">
            <div className="flex items-baseline gap-2">
              <span
                className="font-mono text-3xl font-bold tabular-nums text-white"
                aria-live="polite"
              >
                {mounted ? remaining : "—"}
              </span>
              <span className="text-sm text-white/50">left</span>
            </div>
            <p className="text-xs text-white/40">
              Next slot{" "}
              <span className="font-mono text-indigo-300">
                {mounted ? nextLabel : `1/${CYCLE_SIZE}`}
              </span>
            </p>
          </div>
        </div>
      </div>
    </header>
  );
}

function ProgressRing({ filled }: { filled: number }) {
  const size = 52;
  const stroke = 5;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const progress = filled / CYCLE_SIZE;
  const dash = circumference * progress;

  return (
    <div className="relative" aria-hidden>
      <svg width={size} height={size} className="-rotate-90">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="rgba(255,255,255,0.12)"
          strokeWidth={stroke}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="url(#ringGradient)"
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={`${dash} ${circumference}`}
          className="transition-[stroke-dasharray] duration-500 ease-out"
        />
        <defs>
          <linearGradient id="ringGradient" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#818cf8" />
            <stop offset="100%" stopColor="#f472b6" />
          </linearGradient>
        </defs>
      </svg>
      <span className="absolute inset-0 flex items-center justify-center font-mono text-xs font-semibold tabular-nums text-white">
        {filled}
        <span className="text-white/40">/{CYCLE_SIZE}</span>
      </span>
    </div>
  );
}

function AddForm({
  draft,
  setDraft,
  onSubmit,
  error,
  nextLabel,
}: {
  draft: Draft;
  setDraft: React.Dispatch<React.SetStateAction<Draft>>;
  onSubmit: (e: React.FormEvent) => void;
  error: string | null;
  nextLabel: string;
}) {
  return (
    <form
      onSubmit={onSubmit}
      className="mt-8 rounded-3xl border border-white/10 bg-white/[0.03] p-5 shadow-2xl shadow-black/40 sm:p-6"
    >
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold text-white">Add appointment</h2>
        <span className="rounded-full bg-indigo-500/15 px-3 py-1 font-mono text-xs font-medium text-indigo-200">
          will be {nextLabel}
        </span>
      </div>

      <div className="mt-5 grid gap-4 sm:grid-cols-[1fr_auto_auto]">
        <div className="flex flex-col gap-1.5">
          <label
            htmlFor="title"
            className="text-xs font-medium uppercase tracking-wider text-white/50"
          >
            Name
          </label>
          <input
            id="title"
            type="text"
            value={draft.title}
            onChange={(e) =>
              setDraft((d) => ({ ...d, title: e.target.value }))
            }
            placeholder="gym appointment"
            className="h-11 rounded-xl border border-white/10 bg-black/30 px-3.5 text-sm text-white placeholder:text-white/30 outline-none transition focus:border-indigo-400/60 focus:ring-2 focus:ring-indigo-400/20"
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <label
            htmlFor="start"
            className="text-xs font-medium uppercase tracking-wider text-white/50"
          >
            When
          </label>
          <input
            id="start"
            type="datetime-local"
            value={draft.start}
            onChange={(e) =>
              setDraft((d) => ({ ...d, start: e.target.value }))
            }
            className="h-11 rounded-xl border border-white/10 bg-black/30 px-3.5 text-sm text-white outline-none transition focus:border-indigo-400/60 focus:ring-2 focus:ring-indigo-400/20 [color-scheme:dark]"
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <label
            htmlFor="duration"
            className="text-xs font-medium uppercase tracking-wider text-white/50"
          >
            Length
          </label>
          <select
            id="duration"
            value={draft.durationMinutes}
            onChange={(e) =>
              setDraft((d) => ({
                ...d,
                durationMinutes: Number(e.target.value),
              }))
            }
            className="h-11 rounded-xl border border-white/10 bg-black/30 px-3.5 text-sm text-white outline-none transition focus:border-indigo-400/60 focus:ring-2 focus:ring-indigo-400/20 [color-scheme:dark]"
          >
            {DURATIONS.map((m) => (
              <option key={m} value={m}>
                {m} min
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <p role="alert" className="mt-3 text-sm text-rose-300">
          {error}
        </p>
      )}

      <div className="mt-5 flex items-center justify-between gap-4">
        <p className="text-xs text-white/40">
          Anyone can add — no sign-in needed.
        </p>
        <button
          type="submit"
          className="inline-flex h-11 items-center justify-center rounded-xl bg-gradient-to-r from-indigo-500 to-fuchsia-500 px-6 text-sm font-semibold text-white shadow-lg shadow-indigo-500/25 transition hover:from-indigo-400 hover:to-fuchsia-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-white/70 focus-visible:ring-offset-2 focus-visible:ring-offset-black active:scale-[0.98]"
        >
          Add appointment
        </button>
      </div>
    </form>
  );
}

function AppointmentCard({
  item,
  onEdit,
  onDelete,
}: {
  item: AppointmentWithMeta;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const gcalUrl = googleCalendarUrl(
    item.fullName,
    new Date(item.start),
    item.durationMinutes,
  );

  return (
    <div className="group flex flex-col gap-3 rounded-2xl border border-white/10 bg-white/[0.03] p-4 transition hover:border-white/20 hover:bg-white/[0.05] sm:flex-row sm:items-center sm:gap-4">
      <span className="inline-flex h-11 min-w-14 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500/20 to-fuchsia-500/20 px-2 font-mono text-sm font-bold tabular-nums text-indigo-200 ring-1 ring-inset ring-white/10">
        {item.slot}/{CYCLE_SIZE}
      </span>

      <div className="min-w-0 flex-1">
        <p className="truncate font-medium text-white">{item.title}</p>
        <p className="text-sm text-white/50">
          {formatWhen(item.start)} · {item.durationMinutes} min
        </p>
      </div>

      <div className="flex items-center gap-1.5">
        <a
          href={gcalUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-white/5 px-3 text-xs font-medium text-white/80 ring-1 ring-inset ring-white/10 transition hover:bg-white/10 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
          title="Add this appointment to Google Calendar"
        >
          <GoogleGlyph />
          Sync
        </a>
        <button
          type="button"
          onClick={onEdit}
          className="inline-flex h-9 items-center rounded-lg px-3 text-xs font-medium text-white/60 transition hover:bg-white/5 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
        >
          Edit
        </button>
        <button
          type="button"
          onClick={onDelete}
          aria-label={`Delete ${item.fullName}`}
          className="inline-flex h-9 items-center rounded-lg px-3 text-xs font-medium text-white/60 transition hover:bg-rose-500/15 hover:text-rose-300 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-400"
        >
          Delete
        </button>
      </div>
    </div>
  );
}

function EditRow({
  draft,
  setDraft,
  onSave,
  onCancel,
}: {
  draft: Draft;
  setDraft: React.Dispatch<React.SetStateAction<Draft>>;
  onSave: () => void;
  onCancel: () => void;
}) {
  return (
    <div className="rounded-2xl border border-indigo-400/40 bg-indigo-500/[0.06] p-4">
      <div className="grid gap-3 sm:grid-cols-[1fr_auto_auto]">
        <input
          type="text"
          aria-label="Appointment name"
          value={draft.title}
          onChange={(e) => setDraft((d) => ({ ...d, title: e.target.value }))}
          className="h-10 rounded-lg border border-white/10 bg-black/30 px-3 text-sm text-white outline-none focus:border-indigo-400/60"
        />
        <input
          type="datetime-local"
          aria-label="Appointment date and time"
          value={draft.start}
          onChange={(e) => setDraft((d) => ({ ...d, start: e.target.value }))}
          className="h-10 rounded-lg border border-white/10 bg-black/30 px-3 text-sm text-white outline-none focus:border-indigo-400/60 [color-scheme:dark]"
        />
        <select
          aria-label="Appointment length"
          value={draft.durationMinutes}
          onChange={(e) =>
            setDraft((d) => ({ ...d, durationMinutes: Number(e.target.value) }))
          }
          className="h-10 rounded-lg border border-white/10 bg-black/30 px-3 text-sm text-white outline-none focus:border-indigo-400/60 [color-scheme:dark]"
        >
          {DURATIONS.map((m) => (
            <option key={m} value={m}>
              {m} min
            </option>
          ))}
        </select>
      </div>
      <div className="mt-3 flex justify-end gap-2">
        <button
          type="button"
          onClick={onCancel}
          className="h-9 rounded-lg px-4 text-xs font-medium text-white/60 transition hover:bg-white/5 hover:text-white"
        >
          Cancel
        </button>
        <button
          type="button"
          onClick={onSave}
          className="h-9 rounded-lg bg-indigo-500 px-4 text-xs font-semibold text-white transition hover:bg-indigo-400"
        >
          Save
        </button>
      </div>
    </div>
  );
}

function EmptyState() {
  return (
    <div className="mt-6 rounded-2xl border border-dashed border-white/15 bg-white/[0.02] px-6 py-12 text-center">
      <p className="font-medium text-white">No appointments yet</p>
      <p className="mx-auto mt-1 max-w-sm text-sm text-white/50">
        Add the first one above and it becomes{" "}
        <span className="font-mono text-indigo-300">1/{CYCLE_SIZE}</span>. Fill
        all {CYCLE_SIZE} and the cycle starts fresh.
      </p>
    </div>
  );
}

function Footer() {
  return (
    <footer className="border-t border-white/10 px-5 py-6 sm:px-8">
      <div className="mx-auto max-w-3xl text-xs leading-relaxed text-white/40">
        <p>
          <span className="text-white/60">Public board.</span> Anyone can view
          and edit — no accounts. &ldquo;Sync&rdquo; opens Google Calendar with
          the event pre-filled. This demo persists to your browser&rsquo;s local
          storage.
        </p>
      </div>
    </footer>
  );
}

function GoogleGlyph() {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 24 24"
      aria-hidden
      className="shrink-0"
    >
      <path
        fill="#4285F4"
        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.27-4.74 3.27-8.1z"
      />
      <path
        fill="#34A853"
        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84A11 11 0 0 0 12 23z"
      />
      <path
        fill="#FBBC05"
        d="M5.84 14.1a6.6 6.6 0 0 1 0-4.2V7.06H2.18a11 11 0 0 0 0 9.88l3.66-2.84z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 1.47 14.97.5 12 .5A11 11 0 0 0 2.18 7.06l3.66 2.84C6.71 7.3 9.14 4.75 12 4.75z"
      />
    </svg>
  );
}
