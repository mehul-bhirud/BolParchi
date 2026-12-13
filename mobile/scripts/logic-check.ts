// Checks the pure photo sizing and reminder planning logic. Run: node scripts/logic-check.ts

declare const process: { exit(code: number): never };

const assert = {
  equal(a: unknown, b: unknown) {
    if (a !== b) fail(`${String(a)} !== ${String(b)}`);
  },
  deepEqual(a: unknown, b: unknown) {
    if (JSON.stringify(a) !== JSON.stringify(b)) fail(`${JSON.stringify(a)} !== ${JSON.stringify(b)}`);
  },
  ok(v: boolean, what: string) {
    if (!v) fail(what);
  },
};
function fail(msg: string): never {
  console.error(`logic check FAILED: ${msg}`);
  return process.exit(1);
}

import { resizeTarget } from "../src/camera/resize.ts";
import { alertText, nextCursor, planMedicines, planReminders } from "../src/notify/plan.ts";
import type { Alert, Medicine, TodayDose, TodaySlot, TurnResponse } from "../src/api/types.ts";
import { stepTime, timeLabel } from "../src/home/doseTime.ts";
import { alertLine, asksPhoto, daysLeftText, doseLabel, doseText, isLowStock, isUrgentAlert, languageChanged, needsRefresh, nextSlotName, slotMark, sortAlerts } from "../src/home/view.ts";
import { nextStep, sendTurn, shouldSubmit } from "../src/voice/sendTurn.ts";
import type { Api } from "../src/api/client.ts";
import { createSpeakingFlag, shouldRunNextStep, tapIntent } from "../src/voice/flow.ts";
import { audioForUpload, prefetchIndices } from "../src/voice/prefetch.ts";

const times = { morning: "08:00", afternoon: "13:30", evening: "18:00", night: "21:05" };

// A large landscape photo shrinks by width, a large portrait one by height, a small one is kept.
assert.deepEqual(resizeTarget(4000, 3000), { width: 1600 });
assert.deepEqual(resizeTarget(3000, 4000), { height: 1600 });
assert.equal(resizeTarget(1600, 1200), null);
assert.equal(resizeTarget(0, 0), null);

// Only active slots get a reminder, at their own time; an invalid time is skipped.
assert.deepEqual(planReminders(["morning", "night"], times), [
  { slot: "morning", hour: 8, minute: 0 },
  { slot: "night", hour: 21, minute: 5 },
]);
assert.deepEqual(planReminders(["morning"], { ...times, morning: "8am" }), []);
assert.deepEqual(planReminders([], times), []);

// A medicine's own time adds a reminder; the slot time stays while any medicine in it lacks one.
const med = (slots: Record<string, boolean>, own: Record<string, string | null>) => ({ slots, times: own });
assert.deepEqual(planReminders(["morning"], times, [med({ morning: true }, { morning: "08:30" }), med({ morning: true }, {})]), [
  { slot: "morning", hour: 8, minute: 0 },
  { slot: "morning", hour: 8, minute: 30 },
]);
// Every medicine with its own time drops the slot time; equal times make one reminder.
assert.deepEqual(
  planReminders(["morning"], times, [med({ morning: true }, { morning: "09:15" }), med({ morning: true }, { morning: "09:15" })]),
  [{ slot: "morning", hour: 9, minute: 15 }],
);
// A medicine time equal to another slot's time does not repeat it; a bad own time is ignored.
assert.deepEqual(
  planReminders(["morning", "night"], times, [med({ morning: true, night: true }, { morning: "21:05", night: "bad" })]),
  [{ slot: "morning", hour: 21, minute: 5 }],
);
// Medicines in other slots do not change a slot's reminder; as-needed ones are left out of planning.
assert.deepEqual(planReminders(["night"], times, [med({ morning: true }, { morning: "07:00" })]), [{ slot: "night", hour: 21, minute: 5 }]);
const listed = (as_needed: boolean) => ({ schedulable: true, as_needed, times: { morning: "07:45" }, item: { slots: { morning: true } } }) as unknown as Medicine;
assert.equal(planMedicines([listed(false), listed(true)]).length, 1);

// Times read as 12 hour; the hour wraps and the minute moves in fives.
assert.equal(timeLabel("08:30"), "8:30 AM");
assert.equal(timeLabel("00:05"), "12:05 AM");
assert.equal(timeLabel("12:00"), "12:00 PM");
assert.equal(timeLabel("21:05"), "9:05 PM");
assert.equal(stepTime("23:10", "hour", 1), "00:10");
assert.equal(stepTime("00:10", "hour", -1), "23:10");
assert.equal(stepTime("08:32", "minute", 1), "08:35");
assert.equal(stepTime("08:32", "minute", -1), "08:30");
assert.equal(stepTime("08:55", "minute", 1), "08:00");
assert.equal(stepTime("08:00", "minute", -1), "08:55");

// The server's next flag picks the highlighted card; none is highlighted when nothing is left.
const slotRow = (slot: TodaySlot["slot"], next: boolean): TodaySlot => ({ slot, time: "08:00", state: "upcoming", next, doses: [] });
assert.equal(nextSlotName([slotRow("morning", false), slotRow("afternoon", true), slotRow("evening", false)]), "afternoon");
assert.equal(nextSlotName([slotRow("morning", false), slotRow("night", false)]), null);
// A medicine line shows a time only when the medicine has its own.
const dose = (time: string | null, strength: string | null): TodayDose => ({ medicine_id: "m1", name: "Pan", strength, time, state: "due", passed: false });
assert.deepEqual(doseText(dose(null, "40 mg")), { name: "Pan 40 mg", time: null });
assert.deepEqual(doseText(dose("08:30", null)), { name: "Pan", time: "8:30 AM" });
assert.equal(doseLabel(dose(null, "40 mg")), "Pan 40 mg, due");
assert.equal(doseLabel(dose("20:00", null)), "Pan, at 8:00 PM, due");

// Notification wording is generic for every alert kind.
for (const kind of ["missed_doses", "low_stock", "patient_request", "doing_well", "medicine_out", "unwell", "need_help"] as const) {
  const t = alertText(kind);
  assert.ok(t.body.length > 0 && !/\d/.test(t.body), `alert text for ${kind}`);
}
assert.ok(!alertText("doing_well").body.includes("needs you"), "a check-in does not read as a call for help");

// The cursor moves to the newest alert regardless of time zone spelling.
const alert = (id: number, created_at: string): Alert => ({
  id,
  kind: "low_stock",
  payload: {},
  created_at,
  delivered_at: null,
});
// An empty first poll leaves first-poll mode, so the next alert counts as new.
const seeded = nextCursor([], null);
assert.ok(seeded !== null, "empty first poll yields a cursor");
assert.equal(nextCursor([alert(3, "2026-12-12T11:00:00Z")], seeded), "2026-12-12T11:00:00Z");
assert.equal(nextCursor([], "2026-12-12T10:00:00Z"), "2026-12-12T10:00:00Z");
assert.equal(
  nextCursor([alert(1, "2026-12-12T10:00:00+00:00"), alert(2, "2026-12-12T15:30:00+05:30")], null),
  "2026-12-12T10:00:00+00:00",
);

// Strip marks: tick for done, dot for due, exclamation for unconfirmed or missed, nothing otherwise.
assert.equal(slotMark("done").mark, "\u2713");
assert.equal(slotMark("due").mark, "\u25CF");
assert.equal(slotMark("unconfirmed").mark, "!");
assert.equal(slotMark("missed").mark, "!");
assert.equal(slotMark("upcoming").mark, "");
assert.equal(slotMark("empty").mark, "");

// The strip reloads only when the server version differs from the loaded copy.
assert.ok(needsRefresh(null, 0), "first load");
assert.ok(!needsRefresh(4, 4), "same version");
assert.ok(needsRefresh(4, 5), "newer version");

// Guardian wording: days left, untracked stock, and alert counts.
assert.equal(daysLeftText({ days_left: 5, countable: true, as_needed: false, stock_added: true }), "5 days left");
assert.equal(daysLeftText({ days_left: 1, countable: true, as_needed: false, stock_added: true }), "1 day left");
assert.equal(daysLeftText({ days_left: 0, countable: true, as_needed: false, stock_added: true }), "none left");
assert.equal(daysLeftText({ days_left: null, countable: true, as_needed: false, stock_added: false }), "no stock added yet");
assert.equal(daysLeftText({ days_left: null, countable: false, as_needed: true, stock_added: false }), "as needed");
assert.equal(daysLeftText({ days_left: null, countable: false, as_needed: false, stock_added: false }), "stock not tracked");
assert.ok(isLowStock({ days_left: 2 }) && !isLowStock({ days_left: 9 }) && !isLowStock({ days_left: null }), "low stock");
assert.equal(alertLine({ kind: "missed_doses", payload: { missed_count: 1, not_confirmed_count: 2 } }), "Doses: 1 missed, 2 not confirmed");
assert.equal(alertLine({ kind: "low_stock", payload: { days_left: 2 } }), "Medicine running low: 2 days left");
assert.equal(alertLine({ kind: "doing_well", payload: { urgent: false } }), "The person you look after says they are doing well.");
assert.equal(
  alertLine({ kind: "unwell", payload: { urgent: true, words: "chakkar aa raha hai" } }),
  'The person you look after is feeling unwell. In their words: "chakkar aa raha hai"',
);
assert.equal(alertLine({ kind: "medicine_out", payload: { urgent: true, words: "" } }), "The person you look after has run out of medicine.");
assert.equal(
  alertLine({ kind: "medicine_out", payload: { urgent: true, medicine_id: "m1" } }, "Metformin"),
  "The person you look after has run out of Metformin.",
);
assert.equal(alertLine({ kind: "patient_request", payload: {} }), "Someone you look after asked for your help.");
assert.equal(alertLine({ kind: "need_help", payload: { urgent: true, words: "help me" } }), 'Someone you look after asked for your help. In their words: "help me"');

// Urgent alerts sort first; newest first within each group.
const mk = (id: number, kind: Alert["kind"], created_at: string, payload: Record<string, unknown> = {}) => ({ id, kind, payload, created_at });
const ordered = sortAlerts([
  mk(1, "doing_well", "2026-12-13T12:00:00Z"),
  mk(2, "unwell", "2026-12-13T09:00:00Z", { urgent: true }),
  mk(3, "low_stock", "2026-12-13T11:00:00Z"),
  mk(4, "patient_request", "2026-12-13T10:00:00Z"),
]);
assert.deepEqual(ordered.map((x) => x.id), [4, 2, 1, 3]);
assert.ok(isUrgentAlert(mk(5, "doing_well", "2026-12-13T12:00:00Z", { urgent: true })) && !isUrgentAlert(mk(6, "low_stock", "2026-12-13T12:00:00Z")), "urgent flag");

// Each action maps to one next step; the camera carries its kind and pending id.
const withAction = (type: TurnResponse["action"]["type"], camera_kind: "prescription" | "pack" | null, pending_id: string | null) =>
  ({ action: { type, camera_kind, pending_id } }) as TurnResponse;
assert.deepEqual(nextStep(withAction("none", null, null)), { kind: "none" });
assert.deepEqual(nextStep(withAction("start_dictation", null, "p1")), { kind: "listen" });
assert.deepEqual(nextStep(withAction("confirm", null, "p2")), { kind: "listen" });
assert.deepEqual(nextStep(withAction("ask_photo", "prescription", "p4")), { kind: "listen" });
assert.equal(shouldSubmit("haan", undefined, "device"), true);
assert.equal(shouldSubmit("", "file:///a.wav", "device"), false);
assert.equal(shouldSubmit("", "file:///a.wav", "sarvam"), true);
assert.equal(shouldSubmit("  ", undefined, "sarvam"), false);
assert.deepEqual(nextStep(withAction("open_camera", "pack", "p3")), { kind: "camera", camera: "pack", pendingId: "p3" });

// An image turn sends the pending id in context, a plain turn does not.
const sent: unknown[] = [];
const fakeApi = { turn: async (input: unknown) => (sent.push(input), {} as TurnResponse) } as unknown as Api;
await sendTurn(fakeApi, { imageUri: "file:///x.jpg", event: "image", pendingId: "p3" });
await sendTurn(fakeApi, { transcript: "haan" });
assert.deepEqual((sent[0] as { context: unknown }).context, { event: "image", pending_id: "p3" });
assert.deepEqual((sent[1] as { context: unknown }).context, { event: "press" });

// A release that arrives while the mic is still starting must stop it once started.
import { createPressSession } from "../src/voice/flow.ts";
const tap = createPressSession();
assert.equal(tap.press(), "start");
assert.equal(tap.release(), "defer");
assert.equal(tap.press(), "ignore");
assert.equal(tap.started(), "stop");
tap.ended();
const hold = createPressSession();
assert.equal(hold.press(), "start");
assert.equal(hold.started(), "keep");
assert.equal(hold.release(), "stop");
hold.ended();
assert.equal(hold.release(), "ignore");
assert.equal(hold.press(), "start");
hold.failed();
assert.equal(hold.press(), "start");

// A start that began before a send or cancel must not open the mic afterwards.
import { shouldProceedWithStart } from "../src/voice/flow.ts";
assert.equal(shouldProceedWithStart(3, 3), true);
assert.equal(shouldProceedWithStart(3, 4), false);
const late = createPressSession();
assert.equal(late.press(), "start");
assert.equal(late.release(), "defer");
late.failed();
assert.equal(late.press(), "start");

// A second send while one is in flight is dropped; the next one runs after it ends.
import { createSingleFlight } from "../src/voice/flow.ts";
const flight = createSingleFlight();
let runs = 0;
const first = flight(async () => {
  runs += 1;
  await new Promise((r) => setTimeout(r, 5));
});
assert.equal(await flight(async () => void (runs += 1)), false);
assert.equal(await first, true);
assert.equal(await flight(async () => void (runs += 1)), true);
assert.equal(runs, 2);
await flight(async () => {
  throw new Error("x");
}).catch(() => undefined);
assert.equal(await flight(async () => undefined), true);

// Every non-auth failure of the session check (500, 502, 404, network) is "unreachable", never a throw.
import { ApiError } from "../src/api/client.ts";
import { resolveSession } from "../src/state/resolve.ts";
const meOk = { device: { role: "patient" } } as never;
const failWith = (e: unknown) => async () => {
  throw e;
};
assert.deepEqual(await resolveSession(async () => null, failWith(new Error("unused"))), { kind: "unregistered" });
assert.equal((await resolveSession(async () => "t", async () => meOk)).kind, "ready");
assert.equal((await resolveSession(async () => "t", failWith(new ApiError(401, "unauthorized", "x")))).kind, "unauthorized");
for (const err of [new ApiError(500, "unknown", "x"), new ApiError(502, "unknown", "x"), new ApiError(404, "not_found", "x"), new ApiError(0, "network_error", "x"), new TypeError("boom")]) {
  assert.equal((await resolveSession(async () => "t", failWith(err))).kind, "unreachable");
}

// Signing out cancels reminders and clears the push token first, best effort and bounded in time.
import { cleanupBeforeSignOut, SIGN_OUT_CONFIRM } from "../src/state/signout.ts";

// The sign out prompt says the medicines and history will no longer be reachable.
assert.ok(/medicines/.test(SIGN_OUT_CONFIRM.message) && /history/.test(SIGN_OUT_CONFIRM.message), "sign out warning names the loss");
assert.ok(/no longer/.test(SIGN_OUT_CONFIRM.message), "sign out warning says no longer reachable");
const order: string[] = [];
await cleanupBeforeSignOut({
  cancelReminders: async () => void order.push("reminders"),
  clearPushToken: async () => void order.push("push"),
});
assert.deepEqual(order.slice().sort(), ["push", "reminders"]);
const none: string[] = [];
await cleanupBeforeSignOut({ cancelReminders: async () => void none.push("reminders"), clearPushToken: null });
assert.deepEqual(none, ["reminders"]);
const started = Date.now();
await cleanupBeforeSignOut(
  {
    cancelReminders: async () => {
      throw new Error("native failure");
    },
    clearPushToken: () => new Promise<void>(() => undefined),
  },
  50,
);
assert.ok(Date.now() - started < 1000, "a hung server call does not block sign out");

// Submit uses the text the keyboard reports, not a state copy that may lag by a character.
import { digitsOnly, homeHint, shouldSendAppOpen, submittedText } from "../src/home/view.ts";
assert.equal(submittedText("haan", "haa"), "haan");
assert.equal(submittedText(undefined, "haan"), "haan");
assert.equal(digitsOnly("12 34a56789"), "123456");

// The hint matches what the screen shows: no button for an unpaired guardian.
assert.equal(homeHint({ isGuardian: true, paired: false }), "Pair with a patient to begin.");
assert.equal(homeHint({ isGuardian: true, paired: true }), "Hold the button and speak, or type below.");
assert.equal(homeHint({ isGuardian: false, paired: false }), "Hold the button and speak, or type below.");

// app_open goes out at launch, then at most once per 10 minutes.
const MIN = 60_000;
assert.ok(shouldSendAppOpen(null, 1000), "first launch sends");
assert.ok(!shouldSendAppOpen(1000, 1000 + 9 * MIN), "inside ten minutes");
assert.ok(shouldSendAppOpen(1000, 1000 + 10 * MIN), "after ten minutes");

// Server addresses need http or https; a bare host gets http.
import { normalizeServerUrl } from "../src/api/url.ts";
assert.deepEqual(normalizeServerUrl("192.168.1.5:8000"), { ok: true, url: "http://192.168.1.5:8000" });
assert.deepEqual(normalizeServerUrl(" https://api.example.com/ "), { ok: true, url: "https://api.example.com" });
assert.deepEqual(normalizeServerUrl(""), { ok: true, url: null });
assert.equal(normalizeServerUrl("ftp://host").ok, false);
assert.equal(normalizeServerUrl("http://").ok, false);
assert.equal(normalizeServerUrl("not a url").ok, false);

// Prefetch picks the next hosted lines from the current one, skipping text-only lines, at most three.
const hosted = [{ audio_url: "a" }, { audio_url: null }, { audio_url: "b" }, { audio_url: "c" }, { audio_url: "d" }];
assert.deepEqual(prefetchIndices(hosted, 0), [0, 2, 3]);
assert.deepEqual(prefetchIndices(hosted, 3), [3, 4]);
assert.deepEqual(prefetchIndices([{ audio_url: null }], 0), []);

// Recorded audio is uploaded only when the server transcribes it.
assert.equal(audioForUpload("file:///a.wav", "sarvam"), "file:///a.wav");
assert.equal(audioForUpload("file:///a.wav", "device"), undefined);
// The speaking flag stays on through gaps, and an older call cannot clear a newer one.
const flag = createSpeakingFlag();
assert.equal(flag.active(), false);
flag.begin(1);
assert.equal(flag.active(), true);
flag.clear();
flag.begin(2);
flag.end(1);
assert.equal(flag.active(), true);
flag.end(2);
assert.equal(flag.active(), false);

// A tap while speaking cuts in; an interrupted speech skips the next step.
assert.equal(tapIntent(true), "barge-in");
assert.equal(tapIntent(false), "toggle");
assert.equal(shouldRunNextStep(true), true);
assert.equal(shouldRunNextStep(false), false);

// The app follows a server language switch, and only a real one.
assert.equal(languageChanged("en", "hi"), true);
assert.equal(languageChanged("hi", "hi"), false);
assert.equal(languageChanged("en", undefined), false);

// Camera and Upload buttons show only while a prescription photo is wanted.
assert.equal(asksPhoto("ask_photo"), true);
assert.equal(asksPhoto("confirm"), false);

// Stock photos: the queue stops at six, extra picks are counted as dropped, and it only lives while ask_stock is open.
import { addPhotos, asksStock, photoCountText, queueForAction, roomLeft } from "../src/home/photoQueue.ts";
assert.equal(asksStock("ask_stock"), true);
assert.equal(asksStock("ask_photo"), false);
assert.equal(asksPhoto("ask_stock"), false);
assert.deepEqual(addPhotos([], ["a", "b"]), { queue: ["a", "b"], dropped: 0 });
assert.deepEqual(addPhotos(["a", "b", "c", "d"], ["e", "f", "g"]), { queue: ["a", "b", "c", "d", "e", "f"], dropped: 1 });
assert.deepEqual(addPhotos(["1", "2", "3", "4", "5", "6"], ["x"]), { queue: ["1", "2", "3", "4", "5", "6"], dropped: 1 });
assert.equal(roomLeft(["a", "b"]), 4);
assert.equal(roomLeft(["1", "2", "3", "4", "5", "6"]), 0);
assert.deepEqual(queueForAction(["a"], "ask_stock"), ["a"]);
assert.deepEqual(queueForAction(["a"], "confirm"), []);
assert.deepEqual(queueForAction(["a"], undefined), []);
assert.equal(photoCountText(1), "1 photo");
assert.equal(photoCountText(3), "3 photos");
// The stock step listens for speech like the prescription photo step.
assert.deepEqual(nextStep(withAction("ask_stock", "pack", "p5")), { kind: "listen" });

// Alert banner: only alerts missing from the previous list are new, and the first load shows none.
import { bannerText, newAlerts } from "../src/home/alertBanner.ts";
const mkAlert = (id: number, kind: Alert["kind"], payload: Alert["payload"] = {}): Alert => ({
  id,
  kind,
  payload,
  created_at: "2026-01-01T10:00:00Z",
  delivered_at: null,
});
const listA = [mkAlert(2, "unwell"), mkAlert(1, "low_stock")];
assert.deepEqual(newAlerts(null, listA), []);
assert.deepEqual(newAlerts([1, 2], listA), []);
assert.deepEqual(newAlerts([1], listA).map((a) => a.id), [2]);
assert.deepEqual(newAlerts([], listA).map((a) => a.id), [2, 1]);
assert.equal(bannerText([], () => null), null);
assert.equal(bannerText([mkAlert(3, "doing_well")], () => null), "The person you look after says they are doing well.");
assert.ok(bannerText(listA, () => null)?.endsWith("(+1 more)") === true, "banner counts the other new alerts");
assert.ok(bannerText([mkAlert(4, "medicine_out")], () => "Pan 40")?.includes("Pan 40") === true, "banner names the medicine");

// Several photos are sent as repeated `images` parts in one request.
import { createApi } from "../src/api/client.ts";
let sentForm: FormData | null = null;
const spyApi = createApi({
  baseUrl: () => "http://x",
  getToken: () => "t",
  filePart: (uri) => new Blob([uri]),
  fetchImpl: (async (_url: unknown, init?: { body?: unknown }) => {
    sentForm = init?.body as FormData;
    return new Response("{}", { status: 200 });
  }) as unknown as typeof fetch,
});
await spyApi.turn({ imageUris: ["file:///1.jpg", "file:///2.jpg", "file:///3.jpg"], context: { event: "image" } });
assert.equal((sentForm as FormData | null)?.getAll("images").length, 3);
assert.equal((sentForm as FormData | null)?.getAll("image").length, 0);

console.log("logic check passed");

// A name that already carries its strength is not doubled.
assert.equal(doseText({ name: "Pan 40", strength: "40", time: null }).name, "Pan 40");
assert.equal(doseText({ name: "Pan", strength: "40", time: null }).name, "Pan 40");
