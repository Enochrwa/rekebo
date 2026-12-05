export interface Hour {
  weekday: number; // 0 = Monday
  opens: string; // "HH:MM"
  closes: string;
}
export interface DaySchedule {
  open: boolean;
  opens: string;
  closes: string;
}
export type Schedule = Record<number, DaySchedule>;

export const DAYS = [0, 1, 2, 3, 4, 5, 6] as const;

export function preset(days: readonly number[], opens: string, closes: string): Schedule {
  return Object.fromEntries(DAYS.map((d) => [d, { open: days.includes(d), opens, closes }]));
}
export const PRESET_WEEK = () => preset([0, 1, 2, 3, 4, 5], '08:00', '18:00');
export const PRESET_EVERY = () => preset([0, 1, 2, 3, 4, 5, 6], '08:00', '20:00');

export function toHourPayload(schedule: Schedule): Hour[] {
  return DAYS.flatMap((d) => {
    const day = schedule[d];
    return day?.open && day.closes > day.opens ? [{ weekday: d, opens: day.opens, closes: day.closes }] : [];
  });
}

const WEEKDAY: Record<string, number> = { Mon: 0, Tue: 1, Wed: 2, Thu: 3, Fri: 4, Sat: 5, Sun: 6 };
const toMin = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));

/** The shop's local weekday (0 = Mon) and minutes since midnight at `now`. */
export function localClock(tz: string, now: Date): { weekday: number; minutes: number } {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone: tz, weekday: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(now);
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? '';
  return { weekday: WEEKDAY[get('weekday')] ?? 0, minutes: Number(get('hour')) * 60 + Number(get('minute')) };
}

export interface OpenStatus {
  open: boolean;
  /** When open: today's closing time. */
  until?: string;
  /** When closed: the next opening. */
  next?: { weekday: number; time: string };
}

export function openStatus(hours: Hour[], tz: string, now: Date): OpenStatus {
  const { weekday, minutes } = localClock(tz, now);
  const today = hours.filter((h) => h.weekday === weekday);
  const current = today.find((h) => toMin(h.opens) <= minutes && minutes < toMin(h.closes));
  if (current) return { open: true, until: current.closes };
  for (let i = 0; i < 7; i++) {
    const day = (weekday + i) % 7;
    const later = hours
      .filter((h) => h.weekday === day && (i > 0 || toMin(h.opens) > minutes))
      .sort((a, b) => a.opens.localeCompare(b.opens))[0];
    if (later) return { open: false, next: { weekday: day, time: later.opens } };
  }
  return { open: false };
}

export function weekdayName(weekday: number, locale: string, style: 'long' | 'short' = 'long'): string {
  // 2024-01-01 was a Monday.
  const d = new Date(Date.UTC(2024, 0, 1 + weekday));
  try {
    return new Intl.DateTimeFormat(locale, { weekday: style, timeZone: 'UTC' }).format(d);
  } catch {
    return new Intl.DateTimeFormat('en', { weekday: style, timeZone: 'UTC' }).format(d);
  }
}
