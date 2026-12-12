"""Dose timing: what is due now, what was never confirmed, and what is too old to ask about."""

from datetime import date, datetime, timedelta

from app.domain.schedule import SLOTS, dose_datetime, slot_datetime, zone

WINDOW_BEFORE = timedelta(hours=1)
WINDOW_AFTER = timedelta(hours=3)
RETRO_LIMIT = timedelta(hours=24)


def _age(dose, now, slot_times, tz) -> timedelta:
    return now - dose_datetime(dose, slot_times, tz)


def window_doses(pending: list, now: datetime, slot_times, tz) -> list:
    return [d for d in pending
            if -WINDOW_BEFORE <= _age(d, now, slot_times, tz) <= WINDOW_AFTER]


def next_slot(now: datetime, slot_times, tz, has_doses=None) -> tuple[date, str]:
    """First slot after `now` that has doses, today or tomorrow.

    `has_doses` is a collection of slot names or a predicate; empty means every slot counts.
    """
    if callable(has_doses):
        wanted = [s for s in SLOTS if has_doses(s)]
    else:
        wanted = [s for s in SLOTS if s in set(has_doses or [])]
    wanted = wanted or list(SLOTS)
    local_today = now.astimezone(zone(tz)).date()
    for offset in (0, 1):
        day = local_today + timedelta(days=offset)
        for slot in wanted:
            if slot_datetime(day, slot, slot_times, tz) > now:
                return day, slot
    return local_today + timedelta(days=1), wanted[0]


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
        age = _age(pending[0], now, slot_times, tz)
        if age < -WINDOW_BEFORE:
            return "upcoming"
        if age <= WINDOW_AFTER:
            return "due"
        return "unconfirmed" if age < RETRO_LIMIT else "missed"
    return "missed" if any(d["status"] == "missed" for d in mine) else "done"
