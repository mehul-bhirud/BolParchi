// Keeps reminders in step with the patient, polls guardian alerts, and routes notification taps.

import * as Notifications from "expo-notifications";
import { useRouter } from "expo-router";
import { useEffect, useRef } from "react";
import { AppState } from "react-native";

import { api } from "../api";
import type { Me } from "../api/types";
import * as storage from "../state/storage";
import { pollAlerts, POLL_INTERVAL_MS, registerPushToken } from "./alerts";
import { requestNotificationTurn } from "./tapBus";
import { cancelReminders, syncReminders } from "./reminders";

export function useNotifications(me: Me | null): void {
  const router = useRouter();
  const role = me?.device.role;
  const patient = me?.patient ?? null;
  // A new state_version also covers a medicine time changed by voice or on another phone.
  const slotKey = patient ? JSON.stringify([patient.active_slots, patient.slot_times, me?.state_version]) : "";

  useEffect(() => {
    if (role !== "patient" || !patient) {
      void cancelReminders().catch(() => undefined);
      return;
    }
    void syncReminders(patient).catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [role, slotKey]);

  const guardianPaired = role === "guardian" && !!me?.device.patient_id;
  const polling = useRef(false);
  useEffect(() => {
    if (!guardianPaired) return;
    void registerPushToken(api);
    const poll = async () => {
      if (polling.current) return;
      polling.current = true;
      try {
        const since = await storage.loadAlertCursor();
        const cursor = await pollAlerts(api, since);
        if (cursor && cursor !== since) await storage.saveAlertCursor(cursor);
      } catch {
        // Offline or paired elsewhere: try again on the next tick.
      } finally {
        polling.current = false;
      }
    };
    void poll();
    const timer = setInterval(poll, POLL_INTERVAL_MS);
    const sub = AppState.addEventListener("change", (s) => {
      if (s === "active") void poll();
    });
    return () => {
      clearInterval(timer);
      sub.remove();
    };
  }, [guardianPaired]);

  useEffect(() => {
    const open = (response: Notifications.NotificationResponse) => {
      Notifications.clearLastNotificationResponse();
      router.navigate("/");
      if (response.notification.request.content.data?.kind === "reminder") requestNotificationTurn();
    };
    const last = Notifications.getLastNotificationResponse();
    if (last && last.actionIdentifier === Notifications.DEFAULT_ACTION_IDENTIFIER) open(last);
    const sub = Notifications.addNotificationResponseReceivedListener(open);
    return () => sub.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
}
