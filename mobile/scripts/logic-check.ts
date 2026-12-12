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
import { alertText, nextCursor, planReminders } from "../src/notify/plan.ts";
import type { Alert } from "../src/api/types.ts";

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

// Notification wording is generic for every alert kind.
for (const kind of ["missed_doses", "low_stock", "patient_request"] as const) {
  const t = alertText(kind);
  assert.ok(t.body.length > 0 && !/\d/.test(t.body), `alert text for ${kind}`);
}

// The cursor moves to the newest alert regardless of time zone spelling.
const alert = (id: number, created_at: string): Alert => ({
  id,
  kind: "low_stock",
  payload: {},
  created_at,
  delivered_at: null,
});
assert.equal(nextCursor([], "2026-12-12T10:00:00Z"), "2026-12-12T10:00:00Z");
assert.equal(
  nextCursor([alert(1, "2026-12-12T10:00:00+00:00"), alert(2, "2026-12-12T15:30:00+05:30")], null),
  "2026-12-12T10:00:00+00:00",
);

console.log("logic check passed");
