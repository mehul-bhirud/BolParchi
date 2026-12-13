"""Dose windows, unconfirmed and expired doses, and the day strip."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.domain.doses import expired, next_doses, slot_state, unconfirmed, window_doses

TZ = "Asia/Kolkata"
IST = ZoneInfo(TZ)
TIMES = None


def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=IST)


def dose(day, slot, status="pending", n=1, times=None):
    return {"id": n, "dose_date": date(2026, 12, day).isoformat(), "slot": slot, "status": status, "times": times}


def entries(slots=("morning", "afternoon", "evening", "night"), own=None):
    """(day, slot, own times, key) for Dec 5 and 6; the key is the slot name."""
    return [(date(2026, 12, d), s, (own or {}).get(s), s) for d in (5, 6) for s in slots]


def test_window_is_one_hour_before_to_three_after():
    d = [dose(5, "morning")]
    assert window_doses(d, at(5, 7), TIMES, TZ) == d
    assert window_doses(d, at(5, 11), TIMES, TZ) == d
    assert window_doses(d, at(5, 6, 59), TIMES, TZ) == []
    assert window_doses(d, at(5, 11, 1), TIMES, TZ) == []


def test_unconfirmed_starts_after_window_and_ends_at_24_hours():
    d = [dose(5, "morning")]
    assert unconfirmed(d, at(5, 11), TIMES, TZ) == []
    assert unconfirmed(d, at(5, 11, 1), TIMES, TZ) == d
    assert unconfirmed(d, at(6, 7, 59), TIMES, TZ) == d


def test_dose_24_hours_old_is_expired_not_unconfirmed():
    d = [dose(5, "morning")]
    assert unconfirmed(d, at(6, 8), TIMES, TZ) == []
    assert expired(d, at(6, 8), TIMES, TZ) == d
    assert expired(d, at(6, 7, 59), TIMES, TZ) == []


def test_night_dose_is_still_in_window_at_23_30_and_unconfirmed_after_midnight():
    night = [dose(5, "night")]
    assert window_doses(night, at(5, 23, 30), TIMES, TZ) == night
    assert unconfirmed(night, at(5, 23, 30), TIMES, TZ) == []
    after = [dose(5, "night"), dose(6, "morning", n=2)]
    assert unconfirmed(after, at(6, 0, 30), TIMES, TZ) == [after[0]]


def test_slot_is_grouped_by_local_date_not_utc():
    night = [dose(5, "night")]
    # 21:00 IST is 15:30 UTC on the same date, so UTC 15:00 is still before the window opens
    utc_time = datetime(2026, 12, 5, 15, 30, tzinfo=ZoneInfo("UTC"))
    assert window_doses(night, utc_time, TIMES, TZ) == night
    assert next_doses(datetime(2026, 12, 5, 18, 29, tzinfo=ZoneInfo("UTC")), entries(), TIMES, TZ)[0] == date(2026, 12, 6)


def test_unconfirmed_is_oldest_first():
    later, earlier = dose(5, "evening", n=1), dose(5, "morning", n=2)
    assert unconfirmed([later, earlier], at(5, 23), TIMES, TZ) == [earlier, later]


def test_next_doses_rolls_to_tomorrow_morning_after_the_last_slot():
    assert next_doses(at(5, 21, 30), entries(), TIMES, TZ)[:2] == (date(2026, 12, 6), "morning")
    assert next_doses(at(5, 9), entries(), TIMES, TZ)[:2] == (date(2026, 12, 5), "afternoon")
    assert next_doses(at(5, 9), entries(("night",)), TIMES, TZ)[:2] == (date(2026, 12, 5), "night")
    assert next_doses(at(5, 22), entries(("night", "evening")), TIMES, TZ)[:2] == (date(2026, 12, 6), "evening")
    assert next_doses(at(6, 22), entries(("night",)), TIMES, TZ) is None


def test_own_time_moves_that_medicines_window_and_staleness_only():
    own, plain = dose(5, "morning", n=1, times={"morning": "09:30"}), dose(5, "morning", n=2)
    assert window_doses([own, plain], at(5, 8, 29), TIMES, TZ) == [plain]
    assert window_doses([own, plain], at(5, 8, 30), TIMES, TZ) == [own, plain]
    assert window_doses([own, plain], at(5, 11, 1), TIMES, TZ) == [own]
    assert unconfirmed([own, plain], at(5, 12, 31), TIMES, TZ) == [plain, own]
    assert expired([own, plain], at(6, 8), TIMES, TZ) == [plain] and expired([own], at(6, 9, 30), TIMES, TZ) == [own]


def test_next_doses_uses_own_times_and_lists_only_doses_still_ahead():
    early = {"morning": "06:30"}
    rows = [(date(2026, 12, 5), "morning", early, "early"), (date(2026, 12, 5), "morning", None, "plain")]
    assert next_doses(at(5, 6), rows, TIMES, TZ) == (date(2026, 12, 5), "morning", ["early", "plain"])
    assert next_doses(at(5, 7), rows, TIMES, TZ) == (date(2026, 12, 5), "morning", ["plain"])
    late = [(date(2026, 12, 5), "morning", {"morning": "10:00"}, "late"), (date(2026, 12, 5), "evening", None, "e")]
    assert next_doses(at(5, 9), late, TIMES, TZ) == (date(2026, 12, 5), "morning", ["late"])


def test_slot_state_summaries():
    now = at(5, 12)
    assert slot_state([], "morning", now, TIMES, TZ) == "empty"
    assert slot_state([dose(5, "night")], "night", now, TIMES, TZ) == "upcoming"
    assert slot_state([dose(5, "afternoon")], "afternoon", now, TIMES, TZ) == "due"
    assert slot_state([dose(5, "morning")], "morning", at(5, 12), TIMES, TZ) == "unconfirmed"
    assert slot_state([dose(5, "morning", "taken")], "morning", now, TIMES, TZ) == "done"
    assert slot_state([dose(5, "morning", "missed")], "morning", now, TIMES, TZ) == "missed"
    assert slot_state([dose(5, "morning", "skipped")], "morning", now, TIMES, TZ) == "empty"


def test_slot_state_follows_the_earliest_pending_dose_by_own_time():
    late = dose(5, "morning", n=1, times={"morning": "11:30"})
    early = dose(5, "morning", n=2)
    assert slot_state([late, early], "morning", at(5, 12), TIMES, TZ) == "unconfirmed"
    assert slot_state([late], "morning", at(5, 12), TIMES, TZ) == "due"
