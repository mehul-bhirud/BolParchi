// Pure reminder and alert wording and schedule planning. No native imports.

import type { Alert, Medicine, MedicineTimes, Slot, SlotTimes } from "../api/types.ts";
import { parseHHMM } from "../home/doseTime.ts";

export interface ReminderPlanItem {
  slot: Slot;
  hour: number;
  minute: number;
}

// A scheduled medicine reduced to the slots it uses and its own times.
export interface PlanMedicine {
  slots: Partial<Record<Slot, boolean>>;
  times: MedicineTimes;
}

// Medicines that take part in daily reminders; as-needed and unschedulable ones do not.
export function planMedicines(list: Pick<Medicine, "schedulable" | "as_needed" | "times" | "item">[]): PlanMedicine[] {
  return list
    .filter((m) => m.schedulable && !m.as_needed)
    .map((m) => ({ slots: m.item.slots, times: m.times ?? {} }));
}

// One daily reminder per distinct time. A slot keeps its own time unless every medicine in it has one;
// each medicine's own time adds a reminder. A bad time string is skipped.
export function planReminders(activeSlots: Slot[], slotTimes: SlotTimes, medicines: PlanMedicine[] = []): ReminderPlanItem[] {
  const items: ReminderPlanItem[] = [];
  const seen = new Set<string>();
  const add = (slot: Slot, value: string | null | undefined) => {
    const t = parseHHMM(value);
    if (!t || seen.has(`${t.hour}:${t.minute}`)) return;
    seen.add(`${t.hour}:${t.minute}`);
    items.push({ slot, hour: t.hour, minute: t.minute });
  };
  for (const slot of activeSlots) {
    const using = medicines.filter((m) => m.slots[slot]);
    const own = using.map((m) => m.times[slot]).filter((v): v is string => !!parseHHMM(v));
    if (using.length === 0 || own.length < using.length) add(slot, slotTimes[slot]);
    for (const v of [...own].sort()) add(slot, v);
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
