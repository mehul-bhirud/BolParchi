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


# The hour each period starts; night runs past midnight to the morning.
PERIOD_START = {"morning": 4, "afternoon": 11, "evening": 16, "night": 20}


def period_of(hhmm: str) -> str:
    """The period a clock time falls in: '14:05' is the afternoon."""
    hour = int(hhmm[:2])
    for slot in ("night", "evening", "afternoon", "morning"):
        if hour >= PERIOD_START[slot]:
            return slot
    return "night"


def fit_times(hhmm: str, plain: bool, slot: str | None, slots: list[str]) -> list[tuple[str, str]]:
    """(slot, time) readings of a spoken time that fall in a period the medicine uses.

    A time without AM or PM is tried both ways, skipping 1 to 3 AM, when nobody takes a dose.
    """
    hour, rest = int(hhmm[:2]), hhmm[2:]
    readings = [hhmm]
    if plain and 1 <= hour <= 12:
        readings = [f"{h:02d}{rest}" for h in (hour % 12, hour % 12 + 12) if not 1 <= h <= 3]
    wanted = [slot] if slot else slots
    return [(period_of(r), r) for r in readings if period_of(r) in wanted]


def own_time(times: dict | None, slot: str) -> str | None:
    """A medicine's own HH:MM for a slot, or None when it has none."""
    return (times or {}).get(slot) or None


def slot_datetime(day, slot: str, slot_times: dict | None, tz, own: dict | None = None) -> datetime:
    """When a slot falls on `day`: the medicine's own time if set, else the patient's slot time."""
    text = own_time(own, slot) or (slot_times or {}).get(slot) or DEFAULT_SLOT_TIMES[slot]
    hour, minute = (int(part) for part in text.split(":"))
    return datetime.combine(as_date(day), time(hour, minute), tzinfo=zone(tz))


def dose_datetime(dose: dict, slot_times: dict | None, tz) -> datetime:
    """When a dose is due. Dose rows carry their medicine's own `times` when it has any."""
    return slot_datetime(dose["dose_date"], dose["slot"], slot_times, tz, dose.get("times"))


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
