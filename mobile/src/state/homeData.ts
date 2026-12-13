// Data behind the home screen: the today strip and the guardian view.

import { useFocusEffect } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { AppState } from "react-native";

import { api, type Alert, type Medicine, type Today } from "../api";
import { needsRefresh, sortAlerts } from "../home/view";

const GUARDIAN_POLL_MS = 30_000;

// Reloads /today when the server's state_version differs from the loaded copy, and when the app returns.
// `reload` fetches it again at once, for after a change made on the strip itself.
export function useToday(enabled: boolean, version: number): { today: Today | null; reload: () => Promise<void> } {
  const [today, setToday] = useState<Today | null>(null);
  const loaded = useRef<number | null>(null);

  const load = useCallback(async () => {
    try {
      const t = await api.today();
      loaded.current = t.state_version;
      setToday(t);
    } catch {
      // Keep the last strip; the next change or return to the app retries.
    }
  }, []);

  useEffect(() => {
    if (enabled && needsRefresh(loaded.current, version)) void load();
  }, [enabled, version, load]);

  useEffect(() => {
    if (!enabled) return;
    const sub = AppState.addEventListener("change", (s) => {
      if (s === "active") void load();
    });
    return () => sub.remove();
  }, [enabled, load]);

  return { today, reload: load };
}

// Medicines with days left and the alert list, refreshed on version change, focus, return and a timer.
// `refreshKey` changes after every turn, so an alert made without a version bump still shows at once.
export function useGuardianData(enabled: boolean, version: number, refreshKey = 0) {
  const [medicines, setMedicines] = useState<Medicine[] | null>(null);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    try {
      const [m, a] = await Promise.all([api.medicines(), api.alerts()]);
      setMedicines(m.medicines);
      setAlerts(sortAlerts(a));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, []);

  useEffect(() => {
    if (enabled) void load();
  }, [enabled, version, refreshKey, load]);

  useFocusEffect(
    useCallback(() => {
      if (enabled) void load();
    }, [enabled, load]),
  );

  useEffect(() => {
    if (!enabled) return;
    const timer = setInterval(() => void load(), GUARDIAN_POLL_MS);
    const sub = AppState.addEventListener("change", (s) => {
      if (s === "active") void load();
    });
    return () => {
      clearInterval(timer);
      sub.remove();
    };
  }, [enabled, load]);

  return { medicines, alerts, failed };
}
