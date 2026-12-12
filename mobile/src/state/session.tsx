import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { api, ApiError, setServerUrl, setToken, type Language, type Me, type Role, type SlotTimes } from "../api";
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
    try {
      const token = await storage.loadToken();
      if (!token) {
        setToken(null);
        setMe(null);
        setStatus("unregistered");
        return;
      }
      setToken(token);
      setMe(await api.me());
      setStatus("ready");
    } catch (e) {
      if (e instanceof ApiError && e.code === "unauthorized") {
        await storage.clearToken();
        setToken(null);
        setMe(null);
        setStatus("unregistered");
      } else if (e instanceof ApiError && e.code === "network_error") {
        setStatus("unreachable");
      } else {
        throw e;
      }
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
      if (url) await storage.saveServerUrl(url);
      else await storage.clearServerUrl();
      setServerUrl(url);
      await refresh();
    },
    [refresh],
  );

  const signOut = useCallback(async () => {
    await storage.clearToken();
    await storage.clearAlertCursor();
    setToken(null);
    setMe(null);
    setStatus("unregistered");
  }, []);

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
