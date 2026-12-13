// Pure display rules for the today strip and the guardian view. No native imports.

import type { Alert, Medicine, SlotState, TodayDose, TodaySlot } from "../api/types.ts";
import { timeLabel } from "./doseTime.ts";

export interface SlotMark {
  mark: string;
  label: string;
  tone: "ok" | "due" | "alert" | "quiet";
}

// Tick for done, dot for due, exclamation for unconfirmed or missed.
export function slotMark(state: SlotState): SlotMark {
  switch (state) {
    case "done":
      return { mark: "✓", label: "done", tone: "ok" };
    case "due":
      return { mark: "●", label: "due", tone: "due" };
    case "unconfirmed":
      return { mark: "!", label: "not confirmed", tone: "alert" };
    case "missed":
      return { mark: "!", label: "missed", tone: "alert" };
    case "upcoming":
      return { mark: "", label: "later", tone: "quiet" };
    default:
      return { mark: "", label: "none", tone: "quiet" };
  }
}

// The slot the server marks as next, or null when nothing is left today.
export const nextSlotName = (slots: Pick<TodaySlot, "slot" | "next">[]): TodaySlot["slot"] | null =>
  slots.find((s) => s.next)?.slot ?? null;

// A medicine line on a card: name and strength, plus the time only when the medicine has its own.
export function doseText(d: Pick<TodayDose, "name" | "strength" | "time">): { name: string; time: string | null } {
  // The server name may already carry the strength; never say it twice.
  const name = d.strength && !d.name.includes(d.strength) ? `${d.name} ${d.strength}` : d.name;
  return { name, time: d.time ? timeLabel(d.time) : null };
}

export function doseLabel(d: Pick<TodayDose, "name" | "strength" | "time" | "state">): string {
  const t = doseText(d);
  return `${t.name}${t.time ? `, at ${t.time}` : ""}, ${slotMark(d.state).label}`;
}

export const needsRefresh = (loadedVersion: number | null, seenVersion: number): boolean =>
  loadedVersion === null || loadedVersion !== seenVersion;

export function daysLeftText(m: Pick<Medicine, "days_left" | "countable" | "as_needed" | "stock_added">): string {
  if (m.countable && !m.as_needed && !m.stock_added) return "no stock added yet";
  if (m.days_left === null || !m.countable) return m.as_needed ? "as needed" : "stock not tracked";
  if (m.days_left <= 0) return "none left";
  return m.days_left === 1 ? "1 day left" : `${m.days_left} days left`;
}

export const isLowStock = (m: Pick<Medicine, "days_left">, threshold = 3): boolean =>
  m.days_left !== null && m.days_left <= threshold;

const URGENT_KINDS: ReadonlySet<string> = new Set(["medicine_out", "unwell", "need_help", "patient_request"]);

// Urgent patient messages are those the server flags or whose kind is urgent.
export const isUrgentAlert = (a: Pick<Alert, "kind" | "payload">): boolean =>
  a.payload.urgent === true || URGENT_KINDS.has(a.kind);

// Urgent alerts first, newest first within each group.
export function sortAlerts<T extends Pick<Alert, "kind" | "payload" | "created_at">>(alerts: T[]): T[] {
  return [...alerts].sort(
    (x, y) => Number(isUrgentAlert(y)) - Number(isUrgentAlert(x)) || Date.parse(y.created_at) - Date.parse(x.created_at),
  );
}

// One line per alert; medicineName names the medicine for a medicine_out alert when known.
export function alertLine(a: Pick<Alert, "kind" | "payload">, medicineName?: string | null): string {
  const n = (k: string) => (typeof a.payload[k] === "number" ? (a.payload[k] as number) : 0);
  const words = typeof a.payload.words === "string" && a.payload.words ? ` In their words: "${a.payload.words}"` : "";
  switch (a.kind) {
    case "missed_doses": {
      const parts: string[] = [];
      if (n("missed_count")) parts.push(`${n("missed_count")} missed`);
      if (n("not_confirmed_count")) parts.push(`${n("not_confirmed_count")} not confirmed`);
      return parts.length ? `Doses: ${parts.join(", ")}` : "Doses may have been missed";
    }
    case "low_stock":
      return typeof a.payload.days_left === "number"
        ? `Medicine running low: ${n("days_left")} days left`
        : "A medicine is running low";
    case "doing_well":
      return "The person you look after says they are doing well.";
    case "unwell":
      return `The person you look after is feeling unwell.${words}`;
    case "medicine_out":
      return `The person you look after has run out of ${medicineName || "medicine"}.${words}`;
    default:
      return `Someone you look after asked for your help.${words}`;
  }
}

// The text to send on submit: the keyboard's own text when it gives one, else the state copy.
export function submittedText(eventText: string | undefined, stateText: string): string {
  return eventText ?? stateText;
}

export function digitsOnly(text: string): string {
  return text.replace(/\D/g, "").slice(0, 6);
}

// What the empty home screen says; an unpaired guardian has no talk button.
export function homeHint({ isGuardian, paired }: { isGuardian: boolean; paired: boolean }): string {
  return isGuardian && !paired ? "Pair with a patient to begin." : "Hold the button and speak, or type below.";
}

export const APP_OPEN_GAP_MS = 10 * 60_000;

// app_open goes out at launch and on return, at most once per ten minutes.
export function shouldSendAppOpen(lastSentMs: number | null, nowMs: number): boolean {
  return lastSentMs === null || nowMs - lastSentMs >= APP_OPEN_GAP_MS;
}

/** True when the server switched the reply language, so the app should follow it for listening. */
export const languageChanged = (current: string | undefined, reply: string | undefined): boolean =>
  !!reply && !!current && reply !== current;

/** True while the server waits for a prescription photo, so Camera and Upload buttons show. */
export const asksPhoto = (action: string | undefined): boolean => action === "ask_photo" || action === "open_camera";
