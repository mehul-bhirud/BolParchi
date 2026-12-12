"""Stock arithmetic and the guardian alert rules."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.domain.escalation import alert_counts, low_stock_due, missed_alert_due
from app.domain.stock import after_taken, days_left, daily_units, is_countable
from tests.conftest import make_item

TZ = "Asia/Kolkata"
IST = ZoneInfo(TZ)


def pill(**kw):
    base = dict(amount=1, unit="tablet", slots=["morning", "night"])
    base.update(kw)
    return make_item(**base)


def test_days_left_rounds_down():
    assert days_left(10, pill()) == 5
    assert days_left(11, pill()) == 5
    assert days_left(3, pill(amount=0.5, slots=["morning"])) == 6


def test_liquids_and_as_needed_are_not_counted():
    syrup = pill(unit="ml", amount=5)
    assert not is_countable(syrup)
    assert daily_units(syrup) is None and days_left(100, syrup) is None
    assert days_left(10, pill(as_needed=True)) is None


def test_after_taken_never_goes_below_zero():
    assert after_taken(0.5, pill()) == 0
    assert after_taken(5, pill()) == 4


def dose(day, slot, status):
    return {"dose_date": date(2026, 12, day).isoformat(), "slot": slot, "status": status}


def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=IST)


def counts(doses, now):
    return alert_counts(doses, now, None, TZ)


def test_one_missed_alone_is_below_threshold_two():
    c = counts([dose(5, "morning", "missed")], at(5, 20))
    assert c == {"missed": 1, "not_confirmed": 0}
    assert not missed_alert_due(c, False, 2)


def test_missed_plus_not_confirmed_reach_threshold():
    doses = [dose(5, "morning", "missed"), dose(5, "afternoon", "pending")]
    c = counts(doses, at(5, 20))
    assert c == {"missed": 1, "not_confirmed": 1}
    assert missed_alert_due(c, False, 2)


def test_pending_doses_inside_three_hours_do_not_count():
    doses = [dose(5, "evening", "pending"), dose(5, "night", "pending")]
    c = counts(doses, at(5, 19))
    assert c == {"missed": 0, "not_confirmed": 0}
    assert not missed_alert_due(c, False, 2)


def test_missed_dose_older_than_48_hours_is_ignored():
    # morning of the 3rd is 60 hours before 20:00 on the 5th; night of the 3rd is 47 hours before
    assert counts([dose(3, "morning", "missed")], at(5, 20))["missed"] == 0
    assert counts([dose(3, "night", "missed")], at(5, 20))["missed"] == 1


def test_one_alert_per_day():
    c = {"missed": 3, "not_confirmed": 2}
    assert not missed_alert_due(c, True, 2)


def test_low_stock_rules():
    assert low_stock_due(3, 3, False)
    assert not low_stock_due(4, 3, False)
    assert not low_stock_due(2, 3, True)
    assert not low_stock_due(None, 3, False)
