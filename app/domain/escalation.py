"""When the guardian is told: missed or unconfirmed doses, and low stock."""

from datetime import datetime, timedelta

from app.domain.doses import WINDOW_AFTER
from app.domain.schedule import dose_datetime

ROLLING_WINDOW = timedelta(hours=48)


def alert_counts(doses: list, now: datetime, slot_times, tz) -> dict:
    """Missed and not confirmed doses over the 48 hours ending at `now`."""
    missed = not_confirmed = 0
    for dose in doses:
        age = now - dose_datetime(dose, slot_times, tz)
        if not timedelta(0) <= age <= ROLLING_WINDOW:
            continue
        if dose["status"] == "missed":
            missed += 1
        elif dose["status"] == "pending" and age > WINDOW_AFTER:
            not_confirmed += 1
    return {"missed": missed, "not_confirmed": not_confirmed}


def missed_alert_due(counts: dict, alerted_today: bool, threshold: int) -> bool:
    return not alerted_today and counts["missed"] + counts["not_confirmed"] >= threshold


def low_stock_due(days_left: int | None, threshold: int, alerted_since_rise: bool) -> bool:
    return days_left is not None and days_left <= threshold and not alerted_since_rise
