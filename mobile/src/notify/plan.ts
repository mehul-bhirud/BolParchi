// Pure reminder and alert wording and schedule planning. No native imports.

import type { Alert, Slot, SlotTimes } from "../api/types.ts";

export interface ReminderPlanItem {
  slot: Slot;
  hour: number;
  minute: number;
}

// One daily reminder per active slot at its time; a bad time string is skipped.
export function planReminders(activeSlots: Slot[], slotTimes: SlotTimes): ReminderPlanItem[] {
  const items: ReminderPlanItem[] = [];
  for (const slot of activeSlots) {
    const m = /^([01][0-9]|2[0-3]):([0-5][0-9])$/.exec(slotTimes[slot] ?? "");
    if (m) items.push({ slot, hour: Number(m[1]), minute: Number(m[2]) });
  }
  return items;
}

export const REMINDER_TEXT = { title: "BolParchi", body: "Time for your medicines. Tap to hear what to take." };

// Alert text never carries a medicine name.
export function alertText(kind: Alert["kind"]): { title: string; body: string } {
  switch (kind) {
    case "missed_doses":
      return { title: "BolParchi", body: "Some doses may have been missed. Tap to check." };
    case "low_stock":
      return { title: "BolParchi", body: "A medicine is running low. Tap to check." };
    default:
      return { title: "BolParchi", body: "Your patient needs you. Tap to check." };
  }
}

// Newest created_at among the alerts, or the old cursor when there are none.
export function nextCursor(alerts: Alert[], since: string | null): string | null {
  let latest = since;
  for (const a of alerts) if (latest === null || Date.parse(a.created_at) > Date.parse(latest)) latest = a.created_at;
  return latest;
}
