// Core domain logic for the Twenty Calendar — a rolling cycle of 20 appointments.
// Slots run 1/20 → 20/20; once a cycle fills, numbering starts fresh at 1/20.

export const CYCLE_SIZE = 20;

export type Appointment = {
  id: string;
  title: string;
  /** ISO 8601 string for the appointment start (local time as entered). */
  start: string;
  durationMinutes: number;
  createdAt: number;
};

/** The 1-based slot (1..20) an appointment occupies within its cycle. */
export function slotFor(index: number): number {
  return (index % CYCLE_SIZE) + 1;
}

/** The 1-based cycle number an appointment belongs to. */
export function cycleFor(index: number): number {
  return Math.floor(index / CYCLE_SIZE) + 1;
}

/** The "14/20" style label for a given ordinal position. */
export function labelFor(index: number): string {
  return `${slotFor(index)}/${CYCLE_SIZE}`;
}

/** The full appointment name, e.g. "14/20 gym appointment". */
export function fullNameFor(index: number, title: string): string {
  return `${labelFor(index)} ${title.trim()}`;
}

/**
 * How many slots remain to be filled in the current cycle.
 * A freshly completed (or empty) cycle reports the full 20 available again.
 */
export function remainingInCycle(count: number): number {
  const filled = count % CYCLE_SIZE;
  return filled === 0 ? CYCLE_SIZE : CYCLE_SIZE - filled;
}

/** Slots already filled in the in-progress cycle (0..19). */
export function filledInCycle(count: number): number {
  return count % CYCLE_SIZE;
}

/** True when the last appointment added rounded out a full cycle of 20. */
export function justCompletedCycle(count: number): boolean {
  return count > 0 && count % CYCLE_SIZE === 0;
}

/** The cycle number the next appointment will land in. */
export function currentCycle(count: number): number {
  return Math.floor(count / CYCLE_SIZE) + 1;
}

function toGoogleDate(date: Date): string {
  // 2026-07-14T09:00:00.000Z -> 20260714T090000Z
  return date.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
}

/**
 * Builds a Google Calendar "add event" template URL. Opening it drops the
 * pre-filled event straight into the user's Google Calendar — no API keys,
 * SDKs, or extra dependencies required.
 */
export function googleCalendarUrl(
  name: string,
  start: Date,
  durationMinutes: number,
  details = "Added from the Twenty Calendar.",
): string {
  const end = new Date(start.getTime() + durationMinutes * 60_000);
  const params = new URLSearchParams({
    action: "TEMPLATE",
    text: name,
    dates: `${toGoogleDate(start)}/${toGoogleDate(end)}`,
    details,
  });
  return `https://calendar.google.com/calendar/render?${params.toString()}`;
}

/** Human-friendly date/time formatting with a graceful fallback. */
export function formatWhen(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "Time to be decided";
  return new Intl.DateTimeFormat(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}
