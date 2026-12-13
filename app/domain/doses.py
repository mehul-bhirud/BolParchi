"""Dose timing: what is due now, what was never confirmed, and what is too old to ask about."""

from datetime import datetime, timedelta

from app.domain.schedule import dose_datetime, slot_datetime

WINDOW_BEFORE = timedelta(hours=1)
WINDOW_AFTER = timedelta(hours=3)
RETRO_LIMIT = timedelta(hours=24)


def _age(dose, now, slot_times, tz) -> timedelta:
    return now - dose_datetime(dose, slot_times, tz)


def window_doses(pending: list, now: datetime, slot_times, tz) -> list:
    return [d for d in pending
            if -WINDOW_BEFORE <= _age(d, now, slot_times, tz) <= WINDOW_AFTER]


def next_doses(now: datetime, entries: list, slot_times, tz):
    """Earliest (day, slot, keys) still ahead of `now`, or None.

    `entries` are (day, slot, own_times, key); `keys` are those of that slot whose own time is also ahead.
    """
    ahead = [(slot_datetime(day, slot, slot_times, tz, own), day, slot, key) for day, slot, own, key in entries]
    ahead = [a for a in ahead if a[0] > now]
    if not ahead:
        return None
    _, day, slot, _ = min(ahead, key=lambda a: a[0])
    return day, slot, [key for _, d, s, key in ahead if (d, s) == (day, slot)]


def unconfirmed(pending: list, now: datetime, slot_times, tz) -> list:
    """Pending doses more than 3 hours past their slot but less than 24 hours, oldest first."""
    hits = [d for d in pending if WINDOW_AFTER < _age(d, now, slot_times, tz) < RETRO_LIMIT]
    return sorted(hits, key=lambda d: dose_datetime(d, slot_times, tz))


def expired(pending: list, now: datetime, slot_times, tz) -> list:
    return [d for d in pending if _age(d, now, slot_times, tz) >= RETRO_LIMIT]


def slot_state(doses: list, slot: str, now: datetime, slot_times, tz) -> str:
    """Summary of one slot for the day strip."""
    mine = [d for d in doses if d["slot"] == slot and d["status"] != "skipped"]
    if not mine:
        return "empty"
    pending = [d for d in mine if d["status"] == "pending"]
    if pending:
        age = _age(min(pending, key=lambda d: dose_datetime(d, slot_times, tz)), now, slot_times, tz)
        if age < -WINDOW_BEFORE:
            return "upcoming"
        if age <= WINDOW_AFTER:
            return "due"
        return "unconfirmed" if age < RETRO_LIMIT else "missed"
    return "missed" if any(d["status"] == "missed" for d in mine) else "done"
