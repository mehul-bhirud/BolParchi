"""Sentence assembly. All patient-facing text comes from app/patterns/{lang}.json."""
import json
import pathlib
import re
import unicodedata

from app.vocab import fold

LANGUAGES = ("hi", "mr", "en", "bn")

_PATTERN_DIR = pathlib.Path(__file__).resolve().parent / "patterns"
_SLOT_ORDER = ("morning", "afternoon", "evening", "night")
_HALF_FORM_UNITS = {"tablet"}
_NOT_PLURAL_UNITS = {"ml"}


def _nfc(node):
    if isinstance(node, str):
        return unicodedata.normalize("NFC", node)
    if isinstance(node, dict):
        return {_nfc(k): _nfc(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_nfc(v) for v in node]
    return node


def _load():
    out = {}
    for lang in LANGUAGES:
        with open(_PATTERN_DIR / f"{lang}.json", encoding="utf-8") as fh:
            out[lang] = _nfc(json.load(fh))
    return out


_P = _load()


def _pat(lang):
    if lang not in _P:
        raise ValueError(f"unknown language: {lang!r}")
    return _P[lang]


def _digits(value):
    value = float(value)
    return str(int(value)) if value == int(value) else str(value)


def _count_word(p, value):
    """Word for a card position or daily limit; digits when not in the table."""
    table = p.get("numbers_count", p["numbers"])
    key = _digits(value)
    return table.get(key, key) if float(value) == int(value) else key


def _amount_word(p, amount, unit, at_start):
    key = _digits(amount)
    whole = float(amount) == int(amount)
    if unit == "ml" or key not in p["numbers"] or (not whole and unit not in _HALF_FORM_UNITS):
        return key
    if at_start and "numbers_initial" in p:
        return p["numbers_initial"][key]
    return p["numbers"][key]


def _unit_word(p, unit, amount):
    entry = p["units"].get(unit)
    if isinstance(entry, dict):
        many = float(amount) > 1 and unit not in _NOT_PLURAL_UNITS
        return entry["many"] if many else entry["one"]
    return entry


def _times(p, item):
    slots = item.get("slots") or {}
    chosen = set(slots) if not isinstance(slots, dict) else {k for k, v in slots.items() if v}
    phrases = []
    for s in _SLOT_ORDER:
        if s in chosen:
            key = "night_bedtime" if s == "night" and item.get("bedtime") else s
            phrases.append(p["slots"][key])
    if len(phrases) < 2:
        return phrases[0] if phrases else ""
    return ", ".join(phrases[:-1]) + f" {p['slots']['join']} " + phrases[-1]


def _cap(line):
    return line[:1].upper() + line[1:]


_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def display_name(item):
    """The medicine's name with its strength when known, for example "Pan 40"; the strength is said once."""
    name = item.get("name_heard") or item.get("name_matched") or item.get("name_core") or ""
    strength = (item.get("strength") or "").strip()
    if not name or not strength:
        return name
    number = _NUMBER.search(strength)
    if number and number.group() in _NUMBER.findall(name):
        return name
    if not number and fold(strength) in fold(name):
        return name
    return f"{name} {strength}"


def medicine_lines(item, lang):
    p = _pat(lang)
    L = p["lines"]
    not_said = set(item.get("not_said") or [])
    n_word = _count_word(p, item.get("n", 1))
    name = display_name(item)
    out = [L["name"].format(n=n_word, name=name) if name else L["number_only"].format(n=n_word)]

    if item.get("special"):
        out.append(L["special"])
        return [_cap(x) for x in out]

    times = "" if "slots" in not_said else _times(p, item)
    amount = None if "amount" in not_said else item.get("amount")
    unit = None if "unit" in not_said else item.get("unit")
    if amount is not None:
        unit_word = _unit_word(p, unit, amount) if unit else None
        amount_word = _amount_word(p, amount, unit, at_start=True)
        if unit_word:
            fields = dict(amount=amount_word, unit=unit_word, times=times)
            out.append((L["amount_times"] if times else L["amount_only"]).format(**fields))
        else:
            fields = dict(amount=amount_word, times=times)
            out.append((L["bare_amount_times"] if times else L["bare_amount"]).format(**fields))
    elif times:
        out.append(L["times_only"].format(times=times))

    food = None if "food" in not_said else item.get("food")
    if food:
        out.append(p["food"][food])

    days = None if "duration_days" in not_said else item.get("duration_days")
    if days:
        out.append((L["duration_one"] if days == 1 else L["duration"]).format(days=days))
    elif item.get("continue"):
        out.append(L["continue"])

    if item.get("as_needed"):
        reason = item.get("as_needed_reason")
        if reason:
            out.append(L["as_needed_reason"].format(reason=p["reasons"][reason]))
        else:
            out.append(L["as_needed"])
    if item.get("max_per_day"):
        out.append(L["daily_limit"].format(max=_count_word(p, item["max_per_day"])))

    return [_cap(x) for x in out]


def opening_line(lang, source):
    p = _pat(lang)
    if source not in p["opening"]:
        raise ValueError(f"unknown source: {source!r}")
    return p["opening"][source]


def closing_line(lang):
    return _pat(lang)["closing"]


def check_question(n, lang):
    p = _pat(lang)
    return p["check_question"].format(n=_count_word(p, n))


def ui_text(key, lang):
    p = _pat(lang)
    if key not in p["ui"]:
        raise ValueError(f"unknown ui key: {key!r}")
    return p["ui"][key]


def page_labels(lang):
    """Button and label text for the patient page (from the pattern file's "page" section)."""
    return _pat(lang)["page"]


def dose_phrase(item, lang):
    """Amount word plus unit word, for example "one tablet"; empty when no amount is known."""
    p = _pat(lang)
    amount = item.get("amount")
    if amount is None:
        return ""
    unit = item.get("unit")
    amount_word = _amount_word(p, amount, unit, at_start=False)
    unit_word = _unit_word(p, unit, amount) if unit else None
    return f"{amount_word} {unit_word}" if unit_word else amount_word
