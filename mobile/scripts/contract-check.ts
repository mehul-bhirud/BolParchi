// Registers a patient on a running backend, takes a typed turn and checks every response field
// against the contract types. Run: API_URL=http://localhost:8000 node scripts/contract-check.ts

import { ApiError, createApi } from "../src/api/client.ts";
import { nextStep, sendTurn, sendTypedTurn } from "../src/voice/sendTurn.ts";
import type { Me, Today, TurnResponse } from "../src/api/types.ts";

declare const process: { env: Record<string, string | undefined>; exit(code: number): never };

const baseUrl = process.env.API_URL ?? "http://localhost:8000";
const problems: string[] = [];

function check(ok: boolean, what: string): void {
  if (!ok) problems.push(what);
}

function isObj(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function keysExactly(v: unknown, keys: string[], where: string): v is Record<string, unknown> {
  if (!isObj(v)) {
    problems.push(`${where}: not an object`);
    return false;
  }
  const have = Object.keys(v).sort().join(",");
  const want = [...keys].sort().join(",");
  check(have === want, `${where}: keys [${have}] expected [${want}]`);
  return true;
}

const LANGS = ["hi", "mr", "bn", "en"];
const SLOT_NAMES = ["morning", "afternoon", "evening", "night"];
const HHMM = /^([01][0-9]|2[0-3]):[0-5][0-9]$/;
const KEY = /^[0-9a-f]{64}$/;

function checkMe(me: Me, where: string): void {
  if (!keysExactly(me, ["device", "patient", "state_version"], where)) return;
  keysExactly(me.device, ["id", "role", "language", "patient_id", "has_push_token"], `${where}.device`);
  check(["patient", "guardian"].includes(me.device.role), `${where}.device.role`);
  check(LANGS.includes(me.device.language), `${where}.device.language`);
  check(typeof me.device.has_push_token === "boolean", `${where}.device.has_push_token`);
  if (me.patient !== null) {
    keysExactly(me.patient, ["id", "language", "tz", "slot_times", "active_slots"], `${where}.patient`);
    keysExactly(me.patient.slot_times, SLOT_NAMES, `${where}.patient.slot_times`);
    for (const s of SLOT_NAMES) {
      check(HHMM.test(me.patient.slot_times[s as keyof typeof me.patient.slot_times]), `${where}.slot_times.${s}`);
    }
    check(me.patient.active_slots.every((s) => SLOT_NAMES.includes(s)), `${where}.patient.active_slots`);
  }
  check(Number.isInteger(me.state_version) && me.state_version >= 0, `${where}.state_version`);
}

function checkToday(t: Today): void {
  if (!keysExactly(t, ["date", "slots", "state_version"], "today")) return;
  check(/^\d{4}-\d{2}-\d{2}$/.test(t.date), "today.date");
  check(t.slots.length === 4, "today.slots length");
  const states = ["empty", "upcoming", "due", "done", "unconfirmed", "missed"];
  for (const s of t.slots) {
    keysExactly(s, ["slot", "time", "state", "next", "doses"], "today.slot");
    check(typeof s.next === "boolean", "today.slot.next");
    check(SLOT_NAMES.includes(s.slot), "today.slot.slot");
    check(HHMM.test(s.time), "today.slot.time");
    check(states.includes(s.state), "today.slot.state");
    for (const d of s.doses) {
      keysExactly(d, ["medicine_id", "name", "strength", "time", "state"], "today.dose");
      check(d.strength === null || typeof d.strength === "string", "today.dose.strength");
      check(d.time === null || HHMM.test(d.time), "today.dose.time");
      check(states.includes(d.state), "today.dose.state");
    }
  }
  check(t.slots.filter((s) => s.next).length <= 1, "today: at most one next slot");
}

function checkTurn(r: TurnResponse): void {
  if (!keysExactly(r, ["lines", "action", "state_version", "debug", "language"], "turn")) return;
  check(Array.isArray(r.lines) && r.lines.length > 0, "turn.lines non-empty");
  for (const l of r.lines) {
    if (!isObj(l)) continue;
    const allowed = "audio_url" in l ? ["key", "kind", "language", "text", "audio_url"] : ["key", "kind", "language", "text"];
    keysExactly(l, allowed, "turn.line");
    check(KEY.test(l.key), "turn.line.key");
    check(["fact", "chat"].includes(l.kind), "turn.line.kind");
    check(LANGS.includes(l.language), "turn.line.language");
    check(typeof l.text === "string" && l.text.length > 0, "turn.line.text");
    if (l.kind === "chat") check(l.text.length <= 120, "turn.line chat length");
  }
  keysExactly(r.action, ["type", "camera_kind", "pending_id"], "turn.action");
  check(["none", "confirm", "start_dictation", "open_camera", "ask_photo", "ask_stock"].includes(r.action.type), "turn.action.type");
  check(r.action.camera_kind === null || ["prescription", "pack"].includes(r.action.camera_kind), "turn.action.camera_kind");
  check(r.action.pending_id === null || typeof r.action.pending_id === "string", "turn.action.pending_id");
  keysExactly(r.debug, ["intent", "router", "stt", "ocr", "reply_ids"], "turn.debug");
  check(["llm", "rules"].includes(r.debug.router), "turn.debug.router");
  check(["sarvam", "device", "none"].includes(r.debug.stt), "turn.debug.stt");
  check(r.debug.ocr === null || ["openrouter", "fixture"].includes(r.debug.ocr), "turn.debug.ocr");
  check(Array.isArray(r.debug.reply_ids), "turn.debug.reply_ids");
  check(Number.isInteger(r.state_version) && r.state_version >= 0, "turn.state_version");
}

async function main(): Promise<void> {
  let token: string | null = null;
  const api = createApi({ baseUrl: () => baseUrl, getToken: () => token });

  const cfg = await api.config();
  keysExactly(cfg, ["router", "stt", "ocr", "tts", "push", "languages", "api_version"], "config");

  const reg = await api.register("patient", "hi");
  keysExactly(reg, ["device_id", "token", "role", "patient_id"], "register");
  check(typeof reg.token === "string" && reg.token.length > 0, "register.token");
  check(reg.role === "patient" && typeof reg.patient_id === "string", "register patient fields");
  token = reg.token;

  const me = await api.me();
  checkMe(me, "me");
  check(me.device.id === reg.device_id, "me.device.id matches register");

  checkToday(await api.today());

  checkTurn(await api.turn({ transcript: "abhi kaun si dawai leni hai", context: { event: "press" } }));

  const typed = await sendTypedTurn(api, "abhi kaun si dawai");
  checkTurn(typed);
  check(typed.lines.every((l) => l.text.length > 0), "typed turn lines have text");

  const code = await api.createPairingCode();
  keysExactly(code, ["code", "expires_at"], "pairing code");
  check(/^[0-9]{6}$/.test(code.code), "pairing code format");

  try {
    await api.pair("000000");
    problems.push("pair as patient should be refused");
  } catch (e) {
    check(e instanceof ApiError && e.code === "forbidden", `pair as patient: expected forbidden, got ${String(e)}`);
  }

  const ownAlerts = await api.alerts().catch((e: unknown) => e);
  check(Array.isArray(ownAlerts), `alerts as patient: expected the patient's own list, got ${String(ownAlerts)}`);

  // Seed a regimen through the real flow: start, dictate, prescription photo, spoken yes.
  const step = async (transcript: string, pending: string | null = null): Promise<TurnResponse> => {
    const r = await sendTurn(api, { transcript, pendingId: pending });
    checkTurn(r);
    return r;
  };
  let seeded = await step("parchi record karni hai");
  check(seeded.action.type === "start_dictation", `seed: start should ask for dictation, got ${seeded.action.type}`);
  seeded = await step("Pan 40 ek goli subah shaam khane ke baad 10 din", seeded.action.pending_id);
  check(seeded.action.type === "ask_photo" && seeded.action.camera_kind === "prescription", `seed: dictation should ask for a photo, got ${seeded.action.type}`);
  seeded = await step("skip", seeded.action.pending_id);
  check(seeded.action.type === "confirm", `seed: skip should ask for a yes, got ${seeded.action.type}`);
  seeded = await step("haan", seeded.action.pending_id);
  check(seeded.action.type === "ask_stock", `seed: yes should ask for stock, got ${seeded.action.type}`);
  seeded = await step("skip", seeded.action.pending_id);
  check(seeded.action.type === "none", `seed: skip should close the flow, got ${seeded.action.type}`);
  const seededMe = await api.me();
  checkMe(seededMe, "me after regimen");
  const active = seededMe.patient?.active_slots ?? [];
  check(active.includes("morning") && active.includes("evening"), `me.patient.active_slots after regimen: [${active.join(",")}]`);

  // A guardian pairs with the code and reads alerts in the contract shape.
  const guardianReg = await api.register("guardian", "en");
  const patientToken = token;
  token = guardianReg.token;
  checkMe(await api.pair(code.code), "pair");
  const list = await api.alerts();
  check(Array.isArray(list), "alerts is an array");
  for (const a of list) {
    keysExactly(a, ["id", "kind", "payload", "created_at", "delivered_at"], "alert");
    check(
      ["missed_doses", "low_stock", "patient_request", "doing_well", "medicine_out", "unwell", "need_help"].includes(a.kind),
      "alert.kind",
    );
    check(a.delivered_at === null || typeof a.delivered_at === "string", "alert.delivered_at");
  }
  check((await api.alerts(new Date(Date.now() + 86400000).toISOString())).length === 0, "alerts since the future is empty");
  token = patientToken;
}

// Typed-turn walk through the whole app flow, driving each step by the action the server returns.
async function endToEnd(): Promise<void> {
  let token: string | null = null;
  const api = createApi({ baseUrl: () => baseUrl, getToken: () => token });
  const say = async (text: string, pending: string | null = null): Promise<TurnResponse> => {
    const r = await sendTurn(api, { transcript: text, pendingId: pending });
    checkTurn(r);
    return r;
  };
  const photo = async (marker: string, pending: string | null): Promise<TurnResponse> => {
    const r = await api.turn({
      imageBlob: new Blob([`FIXTURE:${marker}\n`], { type: "image/jpeg" }),
      context: pending ? { event: "image", pending_id: pending } : { event: "image" },
    });
    checkTurn(r);
    return r;
  };

  const reg = await api.register("patient", "hi");
  token = reg.token;
  const patientToken = token;
  const code = await api.createPairingCode();
  const guardianReg = await api.register("guardian", "en");
  const guardianToken = guardianReg.token;
  token = guardianToken;
  checkMe(await api.pair(code.code), "e2e pair");
  token = patientToken;

  let r = await say("parchi record karni hai");
  check(nextStep(r).kind === "listen", `e2e: start prescription should listen, got ${r.action.type}`);
  r = await say("Pan 40 ek goli subah khane se pehle");
  check(r.action.type === "ask_photo", `e2e: dictation should ask for a photo, got ${r.action.type}`);
  r = await say("haan", r.action.pending_id);
  const camera = nextStep(r);
  check(camera.kind === "camera" && camera.camera === "prescription", `e2e: yes should open the camera, got ${r.action.type}`);
  r = await photo("prescription_two_meds", r.action.pending_id);
  check(nextStep(r).kind === "listen", `e2e: photo should ask for a yes, got ${r.action.type}`);
  r = await say("haan", r.action.pending_id);
  check(r.action.type === "ask_stock", `e2e: yes should ask for stock, got ${r.action.type}`);
  r = await say("skip", r.action.pending_id);
  check(r.action.type === "none", `e2e: skip should close the flow, got ${r.action.type}`);

  const strip = await api.today();
  checkToday(strip);
  check(strip.slots.some((s) => s.state !== "empty"), "e2e: today strip shows the saved regimen");
  const seen = (await api.me()).state_version;
  check(seen === strip.state_version, "e2e: me and today share a state_version");

  r = await say("abhi kaun si dawai leni hai");
  check(r.lines.length > 0, "e2e: what now has lines");
  const before = r.state_version;
  r = await say("maine goli le li");
  check(r.state_version >= before, "e2e: logging a dose keeps state_version rising");
  r = await say("maine subah ki goli le li");

  r = await say("stock add karna hai");
  check(r.action.type === "ask_stock" && r.action.camera_kind === "pack", `e2e: add stock should ask for pack photos, got ${r.action.type}`);
  check(nextStep(r).kind === "listen", "e2e: the stock step listens for speech");
  r = await photo("pack_pan_30", r.action.pending_id);
  check(nextStep(r).kind === "listen", `e2e: pack photo should ask for a yes, got ${r.action.type}`);
  r = await say("haan", r.action.pending_id);

  token = guardianToken;
  const meds = await api.medicines();
  check(Array.isArray(meds.medicines) && meds.medicines.length > 0, "e2e: guardian sees the medicines");
  for (const m of meds.medicines) check(m.days_left === null || Number.isInteger(m.days_left), "e2e: medicine days_left");
  for (const m of meds.medicines) check(typeof m.stock_added === "boolean", "e2e: medicine stock_added");
  for (const m of meds.medicines) {
    check(isObj(m.times), "e2e: medicine times is an object");
    for (const [slot, v] of Object.entries(m.times)) {
      check(SLOT_NAMES.includes(slot) && (v === null || HHMM.test(v as string)), "e2e: medicine times values");
    }
  }
  const timed = meds.medicines.find((m) => m.schedulable && SLOT_NAMES.some((s) => m.item.slots[s as keyof typeof m.item.slots]));
  if (timed) {
    const slot = SLOT_NAMES.find((s) => timed.item.slots[s as keyof typeof timed.item.slots]) as keyof typeof timed.item.slots;
    const set = await api.setMedicineTime(timed.id, slot, "08:45");
    check(set.times[slot] === "08:45", "e2e: medicine own time saved");
    token = patientToken;
    // Only that slot carries the own time; a slot already past today may have no dose.
    const inSlot = (await api.today()).slots.find((s) => s.slot === slot)?.doses.find((d) => d.medicine_id === timed.id);
    check(inSlot === undefined || inSlot.time === "08:45", "e2e: today dose shows the medicine's own time");
    token = guardianToken;
    const cleared = await api.setMedicineTime(timed.id, slot, null);
    check(!cleared.times[slot], "e2e: medicine own time removed");
  }
  check(Array.isArray(await api.alerts()), "e2e: guardian alert list");
}

// Tiny valid files for the several-photo checks.
const PNG_2X2 = Uint8Array.from(
  atob("iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAEElEQVR4nGPg4joBRAwQCgAVJgNxc2QHNAAAAABJRU5ErkJggg=="),
  (c) => c.charCodeAt(0),
);
const pngBlob = () => new Blob([PNG_2X2], { type: "image/png" });
const jpegBlob = (marker: string) => new Blob([`FIXTURE:${marker}\n`], { type: "image/jpeg" });

// Several photos go out as repeated `images` parts; more than six is refused with 422.
async function severalPhotos(): Promise<void> {
  let token: string | null = null;
  const api = createApi({ baseUrl: () => baseUrl, getToken: () => token });
  token = (await api.register("patient", "en")).token;

  checkTurn(
    await api.turn({ imageBlobs: [jpegBlob("pack_pan_30"), pngBlob()], context: { event: "image" } }),
  );

  const seven = Array.from({ length: 7 }, () => pngBlob());
  try {
    await api.turn({ imageBlobs: seven, context: { event: "image" } });
    problems.push("seven images should be refused");
  } catch (e) {
    check(e instanceof ApiError && e.status === 422 && e.code === "invalid_request", `seven images: expected 422 invalid_request, got ${String(e)}`);
  }

  const six = Array.from({ length: 6 }, () => pngBlob());
  checkTurn(await api.turn({ imageBlobs: six, context: { event: "image" } }));
}

main()
  .then(endToEnd)
  .then(severalPhotos)
  .then(() => {
    if (problems.length > 0) {
      console.error(`contract check FAILED:\n- ${problems.join("\n- ")}`);
      process.exit(1);
    }
    console.log("contract check passed");
  })
  .catch((e: unknown) => {
    console.error(`contract check FAILED: ${e instanceof Error ? e.message : String(e)}`);
    process.exit(1);
  });
