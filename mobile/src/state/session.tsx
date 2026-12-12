import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, setServerUrl, setToken, type Language, type Me, type Role, type SlotTimes } from "../api";
import { normalizeServerUrl } from "../api/url";
import { cancelReminders } from "../notify/reminders";
import { resolveSession } from "./resolve";
import { cleanupBeforeSignOut } from "./signout";
import * as storage from "./storage";

export type SessionStatus = "loading" | "unregistered" | "ready" | "unreachable";

interface Session {
  status: SessionStatus;
  me: Me | null;
  refresh: () => Promise<void>;
  reloadMe: () => Promise<void>;
  register: (role: Role, language: Language) => Promise<void>;
  setLanguage: (language: Language) => Promise<void>;
  setSlotTimes: (times: SlotTimes) => Promise<void>;
  changeServer: (url: string | null) => Promise<void>;
  signOut: () => Promise<void>;
}

const SessionContext = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<SessionStatus>("loading");
  const [me, setMe] = useState<Me | null>(null);

  const refresh = useCallback(async () => {
    setStatus((s) => (s === "ready" ? s : "loading"));
    const result = await resolveSession(
      async () => {
        const token = await storage.loadToken();
        setToken(token);
        return token;
      },
      () => api.me(),
    );
    if (result.kind === "ready") {
      setMe(result.me);
      setStatus("ready");
    } else if (result.kind === "unreachable") {
      setStatus("unreachable");
    } else {
      // A rejected token cannot update the server, so only the local reminders are cleaned up.
      if (result.kind === "unauthorized") {
        await cleanupBeforeSignOut({ cancelReminders, clearPushToken: null });
        await storage.clearToken();
      }
      setToken(null);
      setMe(null);
      setStatus("unregistered");
    }
  }, []);

  // Background reload of /me that never changes status, so a network blip keeps the screen.
  const reloadMe = useCallback(async () => {
    try {
      setMe(await api.me());
    } catch {
      // Ignored: the next tick retries.
    }
  }, []);

  useEffect(() => {
    (async () => {
      setServerUrl(await storage.loadServerUrl());
      await refresh().catch(() => setStatus("unreachable"));
    })();
  }, [refresh]);

  const register = useCallback(async (role: Role, language: Language) => {
    const res = await api.register(role, language);
    await storage.saveToken(res.token);
    await storage.clearAlertCursor();
    setToken(res.token);
    setMe(await api.me());
    setStatus("ready");
  }, []);

  const setLanguage = useCallback(
    async (language: Language) => {
      await api.updateDevice({ language });
      if (me?.device.role === "patient") await api.updatePatient({ language });
      setMe(await api.me());
    },
    [me],
  );

  const setSlotTimes = useCallback(async (times: SlotTimes) => {
    await api.updatePatient({ slot_times: times });
    setMe(await api.me());
  }, []);

  const changeServer = useCallback(
    async (url: string | null) => {
      const checked = normalizeServerUrl(url ?? "");
      if (!checked.ok) throw new Error(checked.message);
      if (checked.url) await storage.saveServerUrl(checked.url);
      else await storage.clearServerUrl();
      setServerUrl(checked.url);
      await refresh();
    },
    [refresh],
  );

  const signOut = useCallback(async () => {
    await cleanupBeforeSignOut({
      cancelReminders,
      clearPushToken: me?.device.has_push_token ? () => api.updateDevice({ push_token: null }) : null,
    });
    await storage.clearToken();
    await storage.clearAlertCursor();
    setToken(null);
    setMe(null);
    setStatus("unregistered");
  }, [me]);

  const value = useMemo(
    () => ({ status, me, refresh, reloadMe, register, setLanguage, setSlotTimes, changeServer, signOut }),
    [status, me, refresh, reloadMe, register, setLanguage, setSlotTimes, changeServer, signOut],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): Session {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used inside SessionProvider");
  return ctx;
}
