// Guardian alert polling with generic local notifications, plus optional push token registration.

import Constants from "expo-constants";
import * as Notifications from "expo-notifications";
import { Platform } from "react-native";

import type { Api } from "../api/client.ts";
import { alertText, nextCursor } from "./plan";
import { CHANNEL_ID, ensureNotifyReady } from "./reminders";

export const POLL_INTERVAL_MS = 15 * 60 * 1000;

// Fetches alerts after `since`, shows one generic notification each, returns the new cursor.
// With no cursor yet it only records the latest alert, so old alerts do not flood the lock screen.
export async function pollAlerts(api: Api, since: string | null): Promise<string | null> {
  const alerts = await api.alerts(since ?? undefined);
  const cursor = nextCursor(alerts, since);
  if (since === null || alerts.length === 0 || !(await ensureNotifyReady())) return cursor;
  for (const alert of alerts) {
    await Notifications.scheduleNotificationAsync({
      content: { ...alertText(alert.kind), data: { kind: "alert", alert_id: alert.id } },
      trigger: Platform.OS === "android" ? { channelId: CHANNEL_ID } : null,
    });
  }
  return cursor;
}

function projectId(): string | undefined {
  const fromConfig = (Constants.expoConfig?.extra as { eas?: { projectId?: string } } | undefined)?.eas?.projectId;
  return fromConfig ?? Constants.easConfig?.projectId ?? undefined;
}

// Sends the Expo push token to the server when a project id and permission exist; otherwise does nothing.
export async function registerPushToken(api: Api): Promise<boolean> {
  const id = projectId();
  if (!id) return false;
  try {
    if (!(await ensureNotifyReady())) return false;
    const token = await Notifications.getExpoPushTokenAsync({ projectId: id });
    await api.updateDevice({ push_token: token.data });
    return true;
  } catch {
    return false;
  }
}
