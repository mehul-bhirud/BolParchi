// Pure helpers for a medicine's own dose time: parsing, display, stepping and presets. No native imports.

import type { Slot } from "../api/types.ts";

const HHMM = /^([01][0-9]|2[0-3]):([0-5][0-9])$/;

export function parseHHMM(value: string | null | undefined): { hour: number; minute: number } | null {
  const m = HHMM.exec(value ?? "");
  return m ? { hour: Number(m[1]), minute: Number(m[2]) } : null;
}

export const toHHMM = (hour: number, minute: number): string =>
  `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;

// "08:30" reads as "8:30 AM"; a bad value is returned unchanged.
export function timeLabel(value: string): string {
  const t = parseHHMM(value);
  if (!t) return value;
  const h12 = t.hour % 12 === 0 ? 12 : t.hour % 12;
  return `${h12}:${String(t.minute).padStart(2, "0")} ${t.hour < 12 ? "AM" : "PM"}`;
}

export const MINUTE_STEP = 5;

// Moves the hour by one (wrapping) or the minute to the next or previous multiple of five.
export function stepTime(value: string, part: "hour" | "minute", dir: 1 | -1): string {
  const t = parseHHMM(value) ?? { hour: 8, minute: 0 };
  if (part === "hour") return toHHMM((t.hour + dir + 24) % 24, t.minute);
  const steps = 60 / MINUTE_STEP;
  const index = dir === 1 ? Math.floor(t.minute / MINUTE_STEP) + 1 : Math.ceil(t.minute / MINUTE_STEP) - 1;
  return toHHMM(t.hour, ((index % steps) + steps) % steps * MINUTE_STEP);
}

export const TIME_PRESETS: Record<Slot, string[]> = {
  morning: ["07:00", "08:00", "09:00", "10:00"],
  afternoon: ["12:00", "13:00", "14:00", "15:00"],
  evening: ["17:00", "18:00", "19:00", "20:00"],
  night: ["21:00", "22:00", "23:00", "00:00"],
};
