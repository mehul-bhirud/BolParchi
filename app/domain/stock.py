"""Pill counts. Only tablets and capsules are counted; liquids are not."""

import math

COUNTABLE_UNITS = ("tablet", "capsule")


def is_countable(item: dict) -> bool:
    return item.get("unit") in COUNTABLE_UNITS


def daily_units(item: dict) -> float | None:
    if not is_countable(item) or item.get("as_needed"):
        return None
    slots = sum(1 for v in item.get("slots", {}).values() if v)
    amount = item.get("amount")
    if not slots or not amount:
        return None
    return float(amount) * slots


def days_left(units: float, item: dict) -> int | None:
    daily = daily_units(item)
    if daily is None:
        return None
    return math.floor(units / daily + 1e-9)


def after_taken(units: float, item: dict) -> float:
    return max(0.0, units - float(item.get("amount") or 0))
