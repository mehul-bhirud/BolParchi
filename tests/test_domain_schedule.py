"""Schedule rules: which doses exist and when they fall."""

from datetime import date, datetime, timezone

from app.domain.schedule import (doses_for_day, end_date, is_schedulable, item_slots,
                                 slot_datetime)
from tests.conftest import make_item

TZ = "Asia/Kolkata"


def good(**kw):
    base = dict(amount=1, unit="tablet", slots=["morning"], duration_days=10)
    base.update(kw)
    return make_item(**base)


def med(item, start="2026-12-01", end=None, mid="m1"):
    return {"id": mid, "item": item, "start_date": start, "end_date": end,
            "active": True, "schedulable": True}


def test_ten_day_course_ends_on_day_ten():
    item = good()
    end = end_date(date(2026, 12, 1), item)
    assert end == date(2026, 12, 10)
    row = med(item, end=end.isoformat())
    assert doses_for_day([row], date(2026, 12, 1)) == [("m1", "morning")]
    assert doses_for_day([row], date(2026, 12, 10)) == [("m1", "morning")]
    assert doses_for_day([row], date(2026, 12, 11)) == []
    assert doses_for_day([row], date(2026, 11, 30)) == []


def test_continuing_medicine_has_no_end():
    item = good(duration_days=None, **{"continue": True})
    assert end_date(date(2026, 12, 1), item) is None
    assert doses_for_day([med(item)], date(2028, 1, 1)) == [("m1", "morning")]


def test_special_and_as_needed_are_not_schedulable():
    assert not is_schedulable(good(special=True))
    assert not is_schedulable(good(as_needed=True))


def test_missing_duration_still_schedulable_and_ongoing():
    item = good(duration_days=None, flags=["duration_missing"])
    assert is_schedulable(item)
    assert end_date(date(2026, 12, 1), item) is None
    assert "duration_missing" in item["flags"]


def test_blocking_flag_or_conflict_is_not_schedulable():
    assert not is_schedulable(good(flags=["timing_missing"]))
    assert not is_schedulable(good(flags=["name_ambiguous"]))
    assert not is_schedulable(good(conflicts={"strength": ["20", "40"]}))
    assert not is_schedulable(good(amount=None))
    assert not is_schedulable(good(slots=[]))


def test_two_slots_make_two_doses_in_order():
    item = good(slots=["night", "morning"])
    assert item_slots(item) == ["morning", "night"]
    assert doses_for_day([med(item)], date(2026, 12, 2)) == [("m1", "morning"), ("m1", "night")]


def test_inactive_or_unschedulable_rows_make_no_doses():
    row = med(good())
    assert doses_for_day([{**row, "active": False}, {**row, "schedulable": False}],
                         date(2026, 12, 2)) == []


def test_night_slot_is_21_00_in_patient_zone_and_custom_times_win():
    when = slot_datetime(date(2026, 12, 5), "night", None, TZ)
    assert (when.hour, when.minute) == (21, 0)
    assert when.astimezone(timezone.utc) == datetime(2026, 12, 5, 15, 30, tzinfo=timezone.utc)
    custom = slot_datetime("2026-12-05", "morning", {"morning": "06:30"}, TZ)
    assert (custom.hour, custom.minute) == (6, 30)
