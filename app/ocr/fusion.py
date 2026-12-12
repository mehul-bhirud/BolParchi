"""Fuse the dictated medicines with the prescription photo without resolving any conflict.

Each output item is a reader item plus `conflicts` ([{field, voice, photo}]) and `provenance`
({field: voice|photo|both, "item": voice|photo|both}). A field the two sources disagree on is
left empty, listed in `conflicts`, and raises `conflict` plus the usual missing flag.
"""

import copy
import re

from app.matching import match_item
from app.reader import SLOT_KEYS, new_item
from app.vocab import UNIT_TO_FORM, UNIT_WORDS, fold

FIELDS = ("strength", "amount", "unit", "slots", "food", "duration_days")
_NAME_FLAGS = ("name_unmatched", "name_ambiguous")
_DERIVED_FLAGS = ("amount_missing", "timing_missing", "duration_missing", "unit_missing",
                  "special_schedule", *_NAME_FLAGS)
_STRENGTH = re.compile(r"^(\d+(?:\.\d+)?)\s*([a-z]*)$")


# ---------------------------------------------------------------- photo to reader item

_UNIT_BY_WORD = {fold(w): unit for unit, words in UNIT_WORDS.items() for w in words}
_UNIT_BY_WORD.update({fold(u): u for u in UNIT_WORDS})


def normalise_unit(raw):
    """Canonical unit name for a printed unit (case, plural, abbreviation); None when unknown."""
    word = fold((raw or "").strip()).strip(". ")
    return _UNIT_BY_WORD.get(word) or _UNIT_BY_WORD.get(word.removesuffix("s")) \
        or _UNIT_BY_WORD.get(word.removesuffix("(s)"))


def _photo_item(n: int, med: dict, drugs: list) -> dict:
    name = (med.get("name") or "").strip()
    item = new_item(n, name)
    item["name_heard"] = item["name_core"] = name
    item["strength"] = (med.get("strength") or "").strip() or None
    item["amount"] = med.get("amount")
    raw_unit = (med.get("unit") or "").strip()
    item["unit"] = normalise_unit(raw_unit)
    if item["unit"]:
        item["unit_source"] = "said"
        item["form"] = UNIT_TO_FORM.get(item["unit"])
    for slot in med.get("slots") or []:
        if slot == "bedtime":
            item["bedtime"] = True
        else:
            item["slots"][slot] = True
    item["food"] = med.get("food")
    item["duration_days"] = med.get("duration_days")
    if med.get("notes"):
        item["notes"] = med["notes"]
    _set_flags(item)
    item = match_item(item, drugs)
    if raw_unit and not normalise_unit(raw_unit):
        # An unreadable unit is never guessed from the drug list.
        item["unit"] = item["unit_source"] = item["form"] = None
        if item["amount"] is not None and "unit_missing" not in item["flags"]:
            item["flags"].append("unit_missing")
    return item


def _set_flags(item: dict) -> None:
    """Missing-field flags, the same rules the dictation reader uses."""
    flags = []
    if item["special"]:
        flags.append("special_schedule")
    else:
        if item["amount"] is None:
            flags.append("amount_missing")
        if not _slot_set(item) and not item["as_needed"]:
            flags.append("timing_missing")
        if item["duration_days"] is None and not item["continue"] and not item["as_needed"]:
            flags.append("duration_missing")
    item["flags"] = flags + [f for f in item["flags"] if f not in _DERIVED_FLAGS]


# ---------------------------------------------------------------- field access

def _slot_set(item: dict) -> frozenset:
    names = {k for k in SLOT_KEYS if item["slots"].get(k)}
    if item.get("bedtime"):
        names.add("bedtime")
    return frozenset(names)


def _strength_key(value):
    match = _STRENGTH.match(fold(value).replace(" ", "")) if value else None
    return (float(match.group(1)), match.group(2)) if match else fold(value or "")


def _same_strength(a: str, b: str) -> bool:
    ka, kb = _strength_key(a), _strength_key(b)
    if isinstance(ka, tuple) and isinstance(kb, tuple):
        return ka[0] == kb[0] and (not ka[1] or not kb[1] or ka[1] == kb[1])
    return ka == kb


def _value(item: dict, field: str):
    """The value a source stated for `field`, or None when it said nothing."""
    if field == "slots":
        return _slot_set(item) or None
    if field == "unit":
        return None if item.get("unit_source") == "list" else item["unit"]
    if field == "duration_days":
        return "continue" if item["continue"] and item["duration_days"] is None \
            else item["duration_days"]
    return item[field]


def _agree(field: str, a, b) -> bool:
    if field == "strength":
        return _same_strength(a, b)
    if field == "unit":
        return fold(str(a)) == fold(str(b))
    if field == "amount":
        return float(a) == float(b)
    return a == b


def _shown(field: str, value):
    return sorted(value) if field == "slots" else value


# ---------------------------------------------------------------- pairing and merging

def _fold_name(item: dict) -> str:
    return fold(item["name_core"] or item["name_heard"])


def _pairs(voice_item: dict, photo_item: dict) -> bool:
    brand = voice_item["name_matched"]
    if brand and brand == photo_item["name_matched"]:
        return True
    return bool(_fold_name(voice_item)) and _fold_name(voice_item) == _fold_name(photo_item)


def _merge(voice_item: dict, photo_item: dict, drugs: list) -> dict:
    merged = copy.deepcopy(voice_item)
    merged["flags"] = []
    merged["conflicts"] = []
    merged["provenance"] = {"name": "both", "item": "both"}
    conflicted = []
    for field in FIELDS:
        a, b = _value(voice_item, field), _value(photo_item, field)
        if a is None and b is None:
            continue
        if a is not None and b is not None and not _agree(field, a, b):
            merged["conflicts"].append({"field": field, "voice": _shown(field, a),
                                        "photo": _shown(field, b)})
            conflicted.append(field)
            _clear(merged, field)
            continue
        merged["provenance"][field] = "both" if a is not None and b is not None \
            else ("voice" if a is not None else "photo")
        if a is None:
            _take_from_photo(merged, photo_item, field)
    if photo_item.get("notes"):
        merged["notes"] = photo_item["notes"]
    _set_flags(merged)
    merged = match_item(merged, drugs)
    if conflicted:
        for field in conflicted:
            _clear(merged, field)
        if "unit" in conflicted:
            merged["form"] = None
            if merged["amount"] is not None and "unit_missing" not in merged["flags"]:
                merged["flags"].append("unit_missing")
        merged["flags"].append("conflict")
    return merged


def _clear(item: dict, field: str) -> None:
    if field == "slots":
        item["slots"] = {k: False for k in SLOT_KEYS}
        item["bedtime"] = False
    elif field == "unit":
        item["unit"] = item["unit_source"] = None
    elif field == "duration_days":
        item["duration_days"], item["continue"] = None, False
    else:
        item[field] = None


def _take_from_photo(item: dict, photo_item: dict, field: str) -> None:
    if field == "slots":
        item["slots"] = dict(photo_item["slots"])
        item["bedtime"] = photo_item["bedtime"]
    elif field == "unit":
        item["unit"], item["unit_source"] = photo_item["unit"], photo_item["unit_source"]
    else:
        item[field] = photo_item[field]


def _voice_only(item: dict) -> dict:
    out = copy.deepcopy(item)
    out["conflicts"] = []
    out["provenance"] = {"item": "voice"}
    return out


def fuse(voice_items: list, photo_medicines, drugs: list) -> dict:
    """Combine dictated items with photo medicines (None when the photo was skipped)."""
    if photo_medicines is None:
        return {"items": [_voice_only(i) for i in voice_items], "flags": []}

    photo_medicines = [m for m in photo_medicines if (m.get("name") or "").strip()]
    next_n = max((i["n"] for i in voice_items), default=0) + 1
    photo_items = [_photo_item(next_n + k, med, drugs) for k, med in enumerate(photo_medicines)]
    used = [False] * len(photo_items)
    items = []
    for voice_item in voice_items:
        pick = next((k for k, p in enumerate(photo_items)
                     if not used[k] and _pairs(voice_item, p)), None)
        if pick is None:
            items.append(_voice_only(voice_item))
            continue
        used[pick] = True
        items.append(_merge(voice_item, photo_items[pick], drugs))
    for k, photo_item in enumerate(photo_items):
        if not used[k]:
            photo_item["flags"].append("photo_only")
            photo_item["conflicts"] = []
            photo_item["provenance"] = {"item": "photo", "name": "photo", **{
                f: "photo" for f in FIELDS if _value(photo_item, f) is not None}}
            items.append(photo_item)

    for k, item in enumerate(items, 1):
        item["n"] = k
    flags = [f for f in ("conflict", "photo_only") if any(f in i["flags"] for i in items)]
    return {"items": items, "flags": flags}
