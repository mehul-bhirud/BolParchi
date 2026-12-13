// Daily local reminders, one per distinct dose time. Text is generic and never names a medicine.

import * as Notifications from "expo-notifications";
import { Platform } from "react-native";

import { api } from "../api";
import type { Patient } from "../api/types";
import { planMedicines, planReminders, REMINDER_TEXT } from "./plan";

export const CHANNEL_ID = "reminders";
const KIND = "reminder";

Notifications.setNotificationHandler({
  handleNotification: async () => ({
    shouldShowBanner: true,
    shouldShowList: true,
    shouldPlaySound: true,
    shouldSetBadge: false,
  }),
});

// Creates the Android channel and asks for permission; true when notifications may show.
export async function ensureNotifyReady(): Promise<boolean> {
  if (Platform.OS === "android") {
    await Notifications.setNotificationChannelAsync(CHANNEL_ID, {
      name: "Medicine reminders",
      importance: Notifications.AndroidImportance.HIGH,
    });
  }
  const current = await Notifications.getPermissionsAsync();
  if (current.granted) return true;
  if (!current.canAskAgain) return false;
  return (await Notifications.requestPermissionsAsync()).granted;
}

export async function cancelReminders(): Promise<void> {
  const existing = await Notifications.getAllScheduledNotificationsAsync();
  await Promise.all(
    existing
      .filter((n) => n.content.data?.kind === KIND)
      .map((n) => Notifications.cancelScheduledNotificationAsync(n.identifier)),
  );
}

// Replaces this app's reminders with one daily notification per distinct dose time.
export async function syncReminders(patient: Pick<Patient, "active_slots" | "slot_times">): Promise<void> {
  await cancelReminders();
  if (!(await ensureNotifyReady())) return;
  // Without the medicine list, the slot times alone still give a reminder.
  const medicines = await api.medicines().then((r) => planMedicines(r.medicines), () => []);
  for (const item of planReminders(patient.active_slots, patient.slot_times, medicines)) {
    await Notifications.scheduleNotificationAsync({
      content: { ...REMINDER_TEXT, data: { kind: KIND, slot: item.slot } },
      trigger: {
        type: Notifications.SchedulableTriggerInputTypes.DAILY,
        hour: item.hour,
        minute: item.minute,
        channelId: CHANNEL_ID,
      },
    });
  }
}
