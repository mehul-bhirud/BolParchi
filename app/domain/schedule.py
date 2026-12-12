"""Which doses a medicine produces, and when each one falls in the patient's own time zone."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

SLOTS = ("morning", "afternoon", "evening", "night")
DEFAULT_SLOT_TIMES = {"morning": "08:00", "afternoon": "13:00", "evening": "18:00", "night": "21:00"}
DEFAULT_TZ = "Asia/Kolkata"

# Flags that stop an item from being scheduled. A missing duration is not one of them.
BLOCKING_FLAGS = ("amount_missing", "unit_missing", "timing_missing", "name_ambiguous")


def zone(tz) -> ZoneInfo:
    return tz if isinstance(tz, ZoneInfo) else ZoneInfo(tz or DEFAULT_TZ)


def as_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    return value if isinstance(value, date) else date.fromisoformat(value)


def item_slots(item: dict) -> list[str]:
    return [s for s in SLOTS if item.get("slots", {}).get(s)]


def is_schedulable(item: dict) -> bool:
    if item.get("special") or item.get("as_needed"):
        return False
    if not item.get("amount") or not item_slots(item):
        return False
    if item.get("conflicts"):
        return False
    return not any(flag in BLOCKING_FLAGS for flag in item.get("flags", []))


def end_date(start, item: dict) -> date | None:
    days = item.get("duration_days")
    if item.get("continue") or not days:
        return None
    return as_date(start) + timedelta(days=int(days) - 1)


def slot_datetime(day, slot: str, slot_times: dict | None, tz) -> datetime:
    text = (slot_times or {}).get(slot) or DEFAULT_SLOT_TIMES[slot]
    hour, minute = (int(part) for part in text.split(":"))
    return datetime.combine(as_date(day), time(hour, minute), tzinfo=zone(tz))


def dose_datetime(dose: dict, slot_times: dict | None, tz) -> datetime:
    return slot_datetime(dose["dose_date"], dose["slot"], slot_times, tz)


def doses_for_day(medicines: list[dict], day) -> list[tuple]:
    """(medicine id, slot) pairs due on `day` from active, schedulable medicine rows."""
    day = as_date(day)
    out = []
    for med in medicines:
        if not med.get("active", True) or not med.get("schedulable", True):
            continue
        if day < as_date(med["start_date"]):
            continue
        if med.get("end_date") and day > as_date(med["end_date"]):
            continue
        out.extend((med["id"], slot) for slot in item_slots(med["item"]))
    return out
