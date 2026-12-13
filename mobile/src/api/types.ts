// Types for the /api/v2 contract in docs/api/openapi.yaml.

export type Language = "hi" | "mr" | "bn" | "en";
export type Slot = "morning" | "afternoon" | "evening" | "night";
export type Role = "patient" | "guardian";
export type SlotTimes = Record<Slot, string>;

export const LANGUAGES: Language[] = ["hi", "mr", "bn", "en"];
export const SLOTS: Slot[] = ["morning", "afternoon", "evening", "night"];

export interface Config {
  router: "llm" | "rules";
  stt: "sarvam" | "device";
  ocr: "openrouter" | "fixture";
  tts: "sarvam" | "device";
  push: boolean;
  languages: Language[];
  api_version: string;
}

export interface RegisterRequest {
  role: Role;
  language: Language;
}

export interface RegisterResponse {
  device_id: string;
  token: string;
  role: Role;
  patient_id: string | null;
}

export interface Device {
  id: string;
  role: Role;
  language: Language;
  patient_id: string | null;
  has_push_token: boolean;
}

export interface DeviceUpdate {
  push_token?: string | null;
  language?: Language;
}

export interface Patient {
  id: string;
  language: Language;
  tz: string;
  slot_times: SlotTimes;
  active_slots: Slot[];
}

export interface PatientUpdate {
  language?: Language;
  slot_times?: SlotTimes;
}

export interface Me {
  device: Device;
  patient: Patient | null;
  state_version: number;
}

export interface PairingCode {
  code: string;
  expires_at: string;
}

export type TurnEvent = "press" | "app_open" | "notification" | "image";

export interface TurnContext {
  event: TurnEvent;
  pending_id?: string;
}

export interface TurnLine {
  key: string;
  kind: "fact" | "chat";
  language: Language;
  text: string;
  audio_url?: string;
}

export interface TurnAction {
  type: "none" | "confirm" | "start_dictation" | "open_camera" | "ask_photo" | "ask_stock";
  camera_kind: "prescription" | "pack" | null;
  pending_id: string | null;
}

export interface TurnDebug {
  intent: string;
  router: "llm" | "rules";
  stt: "sarvam" | "device" | "none";
  ocr: "openrouter" | "fixture" | null;
  reply_ids: string[];
}

export interface TurnResponse {
  // The reply language after this turn; it changes when the patient clearly speaks another one.
  language: Language;
  lines: TurnLine[];
  action: TurnAction;
  state_version: number;
  debug: TurnDebug;
}

export interface TurnInput {
  audioUri?: string;
  transcript?: string;
  imageUri?: string;
  // Several photos sent together as repeated `images` parts.
  imageUris?: string[];
  // A ready file part, for scripts that run outside React Native.
  imageBlob?: Blob;
  // Ready file parts for several photos, for scripts that run outside React Native.
  imageBlobs?: Blob[];
  context: TurnContext;
}

export type SlotState = "empty" | "upcoming" | "due" | "done" | "unconfirmed" | "missed";

// One medicine's dose in a slot; time is set only when the medicine has its own time for that slot.
export interface TodayDose {
  medicine_id: string;
  name: string;
  strength: string | null;
  time: string | null;
  state: SlotState;
  passed: boolean;
}

export interface TodaySlot {
  slot: Slot;
  time: string;
  state: SlotState;
  // True on exactly one slot: the next one that still has a pending dose today.
  next: boolean;
  doses: TodayDose[];
}

export interface Today {
  date: string;
  slots: TodaySlot[];
  state_version: number;
}

export interface MedicineItem {
  n: number;
  name_heard: string;
  name_core: string;
  name_matched: string | null;
  generic: string | null;
  match_status: "matched" | "ambiguous" | "unmatched" | null;
  match_options: string[];
  strength: string | null;
  form: string | null;
  amount: number | null;
  unit: string | null;
  unit_source: "said" | "list" | "speaker" | null;
  slots: Record<Slot, boolean>;
  bedtime: boolean;
  food: "empty_stomach" | "before" | "after" | "with" | null;
  duration_days: number | null;
  continue: boolean;
  as_needed: boolean;
  as_needed_reason: string | null;
  max_per_day: number | null;
  special: boolean;
  source_text: string;
  flags: string[];
  not_said: string[];
  provenance?: Record<string, "voice" | "photo" | "both">;
  conflicts?: Record<string, { voice: unknown; photo: unknown }>;
}

// A medicine's own dose time per slot ("HH:MM"); a missing or null slot uses the patient's slot time.
export type MedicineTimes = Partial<Record<Slot, string | null>>;

export interface Medicine {
  id: string;
  brand: string | null;
  generic: string | null;
  schedulable: boolean;
  as_needed: boolean;
  source: "voice" | "photo" | "both";
  start_date: string;
  end_date: string | null;
  item: MedicineItem;
  units: number | null;
  days_left: number | null;
  countable: boolean;
  stock_added: boolean;
  times: MedicineTimes;
}

export interface MedicineList {
  medicines: Medicine[];
  state_version: number;
}

export type AlertKind =
  | "missed_doses"
  | "low_stock"
  | "patient_request"
  | "doing_well"
  | "medicine_out"
  | "unwell"
  | "need_help";

export interface Alert {
  id: number;
  kind: AlertKind;
  payload: Record<string, unknown>;
  created_at: string;
  delivered_at: string | null;
}

export type ApiErrorCode =
  | "unauthorized"
  | "forbidden"
  | "invalid_request"
  | "rate_limited"
  | "too_large"
  | "provider_failed"
  | "code_invalid"
  | "not_paired"
  | "not_found"
  | "key_not_set"
  | "voice_unavailable"
  | "network_error"
  | "unknown";
