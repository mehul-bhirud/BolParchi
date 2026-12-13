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
    case "doing_well":
      return { title: "BolParchi", body: "The person you look after says they are doing well. Tap to check." };
    case "unwell":
      return { title: "BolParchi", body: "The person you look after is feeling unwell. Tap to check." };
    case "medicine_out":
      return { title: "BolParchi", body: "The person you look after has run out of medicine. Tap to check." };
    default:
      return { title: "BolParchi", body: "Your patient needs you. Tap to check." };
  }
}

export const EPOCH_CURSOR = "1970-01-01T00:00:00Z";

// Newest created_at among the alerts, or the old cursor when there are none.
// A first poll with no alerts still returns a cursor, so the next alert is notified.
export function nextCursor(alerts: Alert[], since: string | null): string {
  let latest = since ?? EPOCH_CURSOR;
  for (const a of alerts) if (Date.parse(a.created_at) > Date.parse(latest)) latest = a.created_at;
  return latest;
}
