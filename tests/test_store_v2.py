"""Identity, regimen, dose, stock, pending and alert storage. SQLite always, Postgres with TEST_DATABASE_URL."""

import os
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.store import open_store
from tests.conftest import make_item

PG_URL = os.environ.get("TEST_DATABASE_URL")
BACKENDS = ["sqlite"] + (["postgres"] if PG_URL else [])
IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 12, 5, 9, 0, tzinfo=IST)


@pytest.fixture(params=BACKENDS)
def store(request, tmp_path):
    if request.param == "sqlite":
        return open_store(data_dir=tmp_path, database_url="")
    s = open_store(data_dir=tmp_path, database_url=PG_URL)
    s.reset_for_tests()
    return s


@pytest.fixture
def patient(store):
    return store.create_patient("hi", "Asia/Kolkata", None)


def pill(**kw):
    base = dict(name_heard="Pan", name_matched="Pan", generic="pantoprazole", amount=1,
                unit="tablet", slots=["morning", "night"], duration_days=5)
    base.update(kw)
    return make_item(**base)


def entry(item=None, schedulable=True, source="voice"):
    return {"item": item or pill(), "schedulable": schedulable, "source": source}


# ---- identity

def test_device_found_by_token_hash(store, patient):
    device = store.create_device("patient", "hi", patient["id"], "hash-1")
    found = store.device_by_token_hash("hash-1")
    assert found["id"] == device["id"] and found["patient_id"] == patient["id"]
    assert store.device_by_token_hash("other") is None
    assert patient["slot_times"]["night"] == "21:00" and patient["tz"] == "Asia/Kolkata"


def test_guardian_device_gets_patient_after_pairing(store, patient):
    guardian = store.create_device("guardian", "en", None, "hash-g")
    assert guardian["patient_id"] is None
    store.update_device(guardian["id"], patient_id=patient["id"], push_token="ExponentPushToken[x]")
    found = store.device_by_token_hash("hash-g")
    assert found["patient_id"] == patient["id"] and found["push_token"] == "ExponentPushToken[x]"


def test_patient_slot_times_update(store, patient):
    store.update_patient(patient["id"], slot_times={"morning": "07:00"}, language="en")
    again = store.get_patient(patient["id"])
    assert again["slot_times"] == {"morning": "07:00"} and again["language"] == "en"


def test_pairing_code_works_once(store, patient):
    code = store.new_pairing_code(patient["id"], NOW)["code"]
    assert store.use_pairing_code(code, NOW + timedelta(seconds=30)) == patient["id"]
    assert store.use_pairing_code(code, NOW + timedelta(seconds=40)) is None
    assert store.use_pairing_code("000001", NOW) is None


def test_pairing_code_expires_after_ten_minutes(store, patient):
    code = store.new_pairing_code(patient["id"], NOW)["code"]
    assert store.use_pairing_code(code, NOW + timedelta(minutes=10, seconds=1)) is None
    fresh = store.new_pairing_code(patient["id"], NOW)["code"]
    assert store.use_pairing_code(fresh, NOW + timedelta(minutes=10)) == patient["id"]


def test_new_pairing_code_voids_the_earlier_one(store, patient):
    first = store.new_pairing_code(patient["id"], NOW)["code"]
    second = store.new_pairing_code(patient["id"], NOW)["code"]
    if first != second:
        assert store.use_pairing_code(first, NOW) is None
    assert store.use_pairing_code(second, NOW) == patient["id"]


# ---- regimen, doses, stock

def test_doses_are_created_once_per_day(store, patient):
    store.save_medicines(patient["id"], [entry(), entry(pill(slots=["evening"]))], date(2026, 12, 5))
    first = store.ensure_doses(patient["id"], date(2026, 12, 5))
    again = store.ensure_doses(patient["id"], date(2026, 12, 5))
    assert [d["slot"] for d in first] == ["morning", "evening", "night"]
    assert [d["id"] for d in first] == [d["id"] for d in again]
    assert all(d["status"] == "pending" for d in first)


def test_unschedulable_medicine_makes_no_doses_and_countable_gets_zero_stock(store, patient):
    syrup = pill(unit="ml", amount=5)
    saved = store.save_medicines(patient["id"], [entry(), entry(syrup, schedulable=False)],
                                 date(2026, 12, 5))
    assert store.ensure_doses(patient["id"], date(2026, 12, 5))[0]["medicine_id"] == saved[0]["id"]
    assert len(store.list_doses(patient["id"], date(2026, 12, 5), date(2026, 12, 5))) == 2
    assert store.stock_get(saved[0]["id"]) == 0 and store.stock_get(saved[1]["id"]) is None
    assert saved[0]["end_date"] == "2026-12-09" and saved[0]["brand"] == "Pan"


def test_stock_never_goes_below_zero_and_event_holds_real_change(store, patient):
    med = store.save_medicines(patient["id"], [entry()], date(2026, 12, 5))[0]
    assert store.stock_change(med["id"], 3, "pack", NOW) == 3
    assert store.stock_change(med["id"], -5, "taken", NOW) == 0
    assert [e["delta"] for e in store.stock_events(med["id"])] == [3, -3]


def test_pending_action_expires_and_is_removed(store, patient):
    store.pending_put(patient["id"], "confirm_dose", {"dose_ids": [1]}, NOW + timedelta(seconds=300))
    assert store.pending_get(patient["id"], NOW + timedelta(seconds=299))["payload"] == {"dose_ids": [1]}
    assert store.pending_get(patient["id"], NOW + timedelta(seconds=300)) is None
    assert store.pending_get(patient["id"], NOW) is None
    store.pending_put(patient["id"], "units", {}, NOW + timedelta(seconds=300))
    store.pending_put(patient["id"], "confirm_stock", {"n": 2}, NOW + timedelta(seconds=300))
    assert store.pending_get(patient["id"], NOW)["kind"] == "confirm_stock"
    store.pending_clear(patient["id"])
    assert store.pending_get(patient["id"], NOW) is None


def test_deactivate_ends_today_and_skips_only_future_doses(store, patient):
    med = store.save_medicines(patient["id"], [entry()], date(2026, 12, 4))[0]
    store.ensure_doses(patient["id"], date(2026, 12, 4))
    store.ensure_doses(patient["id"], date(2026, 12, 5))
    store.ensure_doses(patient["id"], date(2026, 12, 6))
    store.deactivate_medicine(med["id"], NOW)   # 09:00 on the 5th, morning slot has passed
    rows = {(d["dose_date"], d["slot"]): d["status"]
            for d in store.list_doses(patient["id"], date(2026, 12, 4), date(2026, 12, 6))}
    assert rows[("2026-12-04", "morning")] == "pending"
    assert rows[("2026-12-05", "morning")] == "pending"
    assert rows[("2026-12-05", "night")] == "skipped"
    assert rows[("2026-12-06", "morning")] == "skipped"
    assert store.get_medicine(med["id"])["end_date"] == "2026-12-05"
    assert store.list_medicines(patient["id"], active_only=True) == []
    assert len(store.list_medicines(patient["id"], active_only=False)) == 1


def test_deactivate_uses_the_patients_local_date(store, patient):
    med = store.save_medicines(patient["id"], [entry()], date(2026, 12, 4))[0]
    store.deactivate_medicine(med["id"], datetime(2026, 12, 5, 20, 0, tzinfo=timezone.utc))  # 01:30 on the 6th IST
    assert store.get_medicine(med["id"])["end_date"] == "2026-12-06"


def test_state_version_rises_on_writes_not_reads(store, patient):
    pid = patient["id"]
    v0 = store.state_version(pid)
    med = store.save_medicines(pid, [entry()], date(2026, 12, 5))[0]
    v1 = store.state_version(pid)
    store.list_medicines(pid)
    store.ensure_doses(pid, date(2026, 12, 5))
    store.pending_get(pid, NOW)
    assert store.state_version(pid) == v1 > v0
    dose = store.list_doses(pid, date(2026, 12, 5), date(2026, 12, 5))[0]
    store.set_dose_status(dose["id"], "taken", NOW, "voice")
    v2 = store.state_version(pid)
    store.stock_change(med["id"], 10, "pack", NOW)
    assert v2 > v1 and store.state_version(pid) > v2
    got = store.list_doses(pid, date(2026, 12, 5), date(2026, 12, 5))[0]
    assert got["status"] == "taken" and got["source"] == "voice"


def test_spoken_lines_round_trip(store):
    store.spoken_put("k1", "hi", "Pan subah ek goli")
    assert store.spoken_get("k1")["text"] == "Pan subah ek goli"
    assert store.spoken_get("missing") is None


def test_alerts_respect_since_and_delivery(store, patient):
    first = store.add_alert(patient["id"], "missed_doses", {"missed_count": 1}, NOW)
    store.add_alert(patient["id"], "low_stock", {"days_left": 2}, NOW + timedelta(hours=1))
    assert [a["kind"] for a in store.list_alerts(patient["id"], None)] == ["missed_doses", "low_stock"]
    later = store.list_alerts(patient["id"], NOW + timedelta(minutes=1))
    assert [a["kind"] for a in later] == ["low_stock"] and later[0]["payload"] == {"days_left": 2}
    assert first["delivered_at"] is None
    store.mark_alert_delivered(first["id"], NOW)
    assert store.list_alerts(patient["id"], None)[0]["delivered_at"] is not None


def test_recording_is_stored(store, patient):
    store.add_recording(patient["id"], "rec/1.m4a", "pan subah", NOW)
    row = store._run("SELECT * FROM recordings WHERE patient_id = ?", (patient["id"],), "one")
    assert row["path"] == "rec/1.m4a" and row["transcript"] == "pan subah"


# ---- claiming, listing, start of counting

def test_pending_can_be_claimed_only_once(store, patient):
    store.pending_put(patient["id"], "confirm_stock", {"n": 2}, NOW + timedelta(seconds=300))
    assert store.pending_clear(patient["id"]) is True
    assert store.pending_clear(patient["id"]) is False
    assert store.pending_get(patient["id"], NOW) is None


def test_list_patients_and_devices(store, patient):
    other = store.create_patient("en", "Asia/Kolkata", None)
    store.create_device("patient", "hi", patient["id"], "h-p")
    guardian = store.create_device("guardian", "en", None, "h-g")
    store.update_device(guardian["id"], patient_id=patient["id"], push_token="ExponentPushToken[x]")
    assert {p["id"] for p in store.list_patients()} == {patient["id"], other["id"]}
    assert len(store.list_devices(patient["id"])) == 2
    guardians = store.list_devices(patient["id"], role="guardian")
    assert [d["push_token"] for d in guardians] == ["ExponentPushToken[x]"]
    assert store.list_devices(other["id"]) == []


def test_slots_before_saving_are_not_created_on_the_start_date(store, patient):
    evening = datetime(2026, 12, 5, 19, 30, tzinfo=IST)
    store.save_medicines(patient["id"], [entry(pill(slots=["morning", "afternoon", "evening", "night"]))],
                         date(2026, 12, 5), now=evening)
    today = store.ensure_doses(patient["id"], date(2026, 12, 5))
    assert [d["slot"] for d in today] == ["night"]
    tomorrow = store.ensure_doses(patient["id"], date(2026, 12, 6))
    assert len(tomorrow) == 4


def test_alert_cursor_sees_an_alert_made_in_the_same_second(store, patient):
    first = store.add_alert(patient["id"], "patient_request", {}, NOW)
    store.add_alert(patient["id"], "patient_request", {}, NOW + timedelta(milliseconds=400))
    later = store.list_alerts(patient["id"], datetime.fromisoformat(first["created_at"]))
    assert [a["id"] for a in later] != [] and first["id"] not in [a["id"] for a in later]
    assert len(later) == 1


def test_alert_with_the_same_key_is_stored_once(store, patient):
    one = store.add_alert(patient["id"], "missed_doses", {}, NOW, dedupe_key="missed:2026-12-05")
    again = store.add_alert(patient["id"], "missed_doses", {}, NOW, dedupe_key="missed:2026-12-05")
    assert one is not None and again is None
    assert len(store.list_alerts(patient["id"], None)) == 1
    assert store.add_alert(patient["id"], "missed_doses", {}, NOW, dedupe_key="missed:2026-12-06")


def test_expired_pending_read_does_not_delete_a_row_written_meanwhile(store, patient):
    pid = patient["id"]
    store.pending_put(pid, "confirm_stop", {"medicine_id": "m"}, NOW)
    real = store._run

    def racing(sql, params=(), fetch=None):
        row = real(sql, params, fetch)
        if sql.startswith("SELECT * FROM pending_actions"):
            store.pending_put(pid, "confirm_regimen", {"items": []}, NOW + timedelta(minutes=5))
        return row

    store._run = racing
    try:
        assert store.pending_get(pid, NOW + timedelta(minutes=1)) is None
    finally:
        store._run = real
    assert store.pending_get(pid, NOW + timedelta(minutes=2))["kind"] == "confirm_regimen"
