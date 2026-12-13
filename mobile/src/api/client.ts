// Typed client for /api/v2. No native imports, so scripts can run it under Node.

import type {
  Alert,
  ApiErrorCode,
  Config,
  DeviceUpdate,
  Device,
  Language,
  Medicine,
  MedicineList,
  MedicineTimes,
  Me,
  PairingCode,
  Patient,
  PatientUpdate,
  RegisterResponse,
  Role,
  Slot,
  Today,
  TurnInput,
  TurnResponse,
} from "./types.ts";

export class ApiError extends Error {
  status: number;
  code: ApiErrorCode;

  constructor(status: number, code: ApiErrorCode, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export interface ApiOptions {
  baseUrl: () => string;
  getToken: () => string | null | Promise<string | null>;
  fetchImpl?: typeof fetch;
  // Turns a local file uri into an uploadable part; the app passes a statically imported one.
  filePart?: (uri: string) => Blob | Promise<Blob>;
}

type Query = Record<string, string | undefined>;

interface RequestOptions {
  method?: string;
  query?: Query;
  json?: unknown;
  form?: FormData;
  auth?: boolean;
  timeoutMs?: number;
}

const KNOWN_CODES: ApiErrorCode[] = [
  "unauthorized",
  "forbidden",
  "invalid_request",
  "rate_limited",
  "too_large",
  "provider_failed",
  "code_invalid",
  "not_paired",
  "not_found",
  "key_not_set",
  "voice_unavailable",
];

function asCode(value: unknown): ApiErrorCode {
  return KNOWN_CODES.find((c) => c === value) ?? "unknown";
}

// Fallback for Node scripts, which never import expo-file-system at load time.
async function lazyFilePart(uri: string): Promise<Blob> {
  const { File } = await import("expo-file-system");
  return new File(uri) as unknown as Blob;
}

export function createApi(options: ApiOptions) {
  const doFetch = options.fetchImpl ?? fetch;
  const filePart = options.filePart ?? lazyFilePart;

  async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
    const url = new URL(`${options.baseUrl().replace(/\/+$/, "")}/api/v2${path}`);
    for (const [k, v] of Object.entries(opts.query ?? {})) {
      if (v !== undefined) url.searchParams.set(k, v);
    }
    const headers: Record<string, string> = { Accept: "application/json" };
    if (opts.auth !== false) {
      const token = await options.getToken();
      if (token) headers.Authorization = `Bearer ${token}`;
    }
    let body: BodyInit | undefined;
    if (opts.json !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(opts.json);
    } else if (opts.form) {
      body = opts.form;
    }

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), opts.timeoutMs ?? 20000);
    let res: Response;
    try {
      res = await doFetch(url.toString(), { method: opts.method ?? "GET", headers, body, signal: controller.signal });
    } catch {
      throw new ApiError(0, "network_error", "Server not reachable");
    } finally {
      clearTimeout(timer);
    }

    const text = await res.text();
    let data: unknown = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = null;
    }
    if (!res.ok) {
      const err = (data as { error?: { code?: unknown; message?: unknown } } | null)?.error;
      throw new ApiError(res.status, asCode(err?.code), typeof err?.message === "string" ? err.message : res.statusText);
    }
    return data as T;
  }

  return {
    config: () => request<Config>("/config", { auth: false }),

    register: (role: Role, language: Language) =>
      request<RegisterResponse>("/register", { method: "POST", json: { role, language }, auth: false }),

    me: () => request<Me>("/me"),

    updateDevice: (fields: DeviceUpdate) => request<Device>("/device", { method: "PATCH", json: fields }),

    updatePatient: (fields: PatientUpdate) => request<Patient>("/patient", { method: "PATCH", json: fields }),

    createPairingCode: () => request<PairingCode>("/pairing-codes", { method: "POST" }),

    pair: (code: string) => request<Me>("/pair", { method: "POST", json: { code } }),

    turn: async (input: TurnInput) => {
      const form = new FormData();
      if (input.audioUri) form.append("audio", await filePart(input.audioUri));
      if (input.transcript !== undefined) form.append("transcript", input.transcript);
      if (input.imageBlob) form.append("image", input.imageBlob, "photo.jpg");
      else if (input.imageUri) form.append("image", await filePart(input.imageUri));
      for (const blob of input.imageBlobs ?? []) form.append("images", blob, "photo.jpg");
      for (const uri of input.imageUris ?? []) form.append("images", await filePart(uri));
      form.append("context", JSON.stringify(input.context));
      return request<TurnResponse>("/turn", { method: "POST", form, timeoutMs: 60000 });
    },

    today: (date?: string) => request<Today>("/today", { query: { date } }),

    medicines: () => request<MedicineList>("/medicines"),

    // Sets or clears (time null) one medicine's own time for a slot.
    setMedicineTime: (id: string, slot: Slot, time: string | null) => {
      const times: MedicineTimes = { [slot]: time };
      return request<Medicine>(`/medicines/${encodeURIComponent(id)}`, { method: "PATCH", json: { times } });
    },

    alerts: (since?: string) =>
      request<{ alerts: Alert[] }>("/alerts", { query: { since } }).then((r) => r.alerts),

    // Absolute URL plus auth header for a line's audio_url, for the audio player.
    audioSource: async (audioUrl: string) => {
      const token = await options.getToken();
      const root = options.baseUrl().replace(/\/+$/, "");
      const path = audioUrl.startsWith("/api/") ? audioUrl : `/api/v2/${audioUrl.replace(/^\/+/, "")}`;
      const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};
      return { uri: `${root}${path}`, headers };
    },
  };
}

export type Api = ReturnType<typeof createApi>;
