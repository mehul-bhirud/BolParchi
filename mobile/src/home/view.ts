// Pure display rules for the today strip and the guardian view. No native imports.

import type { Alert, Medicine, SlotState } from "../api/types.ts";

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

export function alertLine(a: Pick<Alert, "kind" | "payload">): string {
  const n = (k: string) => (typeof a.payload[k] === "number" ? (a.payload[k] as number) : 0);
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
    default:
      return "Your patient asked for you";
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
