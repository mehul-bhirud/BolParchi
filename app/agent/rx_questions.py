"""Guided questions for what a dictated prescription still lacks, and the plain-rules reading of the answers."""
import copy
import re

from app import sentences
from app.agent import dictation_ai, rules
from app.matching import UNIT_FORMS
from app.ocr import fusion
from app import vocab
from app.vocab import fold

FIELDS = ("name", "amount", "times", "food", "days")
_QUESTION_IDS = {"name": "rx.ask_name", "amount": "rx.ask_amount", "times": "rx.ask_times", "food": "rx.ask_food",
                 "days": "rx.ask_days"}
_ENGLISH = {"name": "Which medicine is {name}?", "amount": "How much {name} to take each time?",
            "times": "When to take {name}: which times of day, or how many times a day?",
            "food": "Take {name} before food or after food?",
            "days": "For how many days to take {name}?"}
_MAX_AMOUNT = 50
# Most tablets or capsules a single dose may be; a bigger number is a stock count, not a dose.
_MAX_UNIT_DOSE = 4
_NAME_KEYS = ("name_heard", "name_core", "name_matched", "generic", "match_status", "match_options", "form")
_MAX_DAYS = 365
_DAY_WORDS = {fold(w) for w in ("day", "days", "din", "दिन", "दिवस", "দিন")}
_WEEK_WORDS = {fold(w) for w in ("week", "weeks", "hafta", "hafte", "हफ्ता", "हफ्ते", "आठवडा", "आठवडे", "সপ্তাহ")}
_TIME_WORDS = {fold(w) for w in ("time", "times", "baar", "bar", "बार", "वेळा", "বার")}
_COUNT_WORDS = {"once": 1, "twice": 2, "thrice": 3}
_CONTINUE = [tuple(rules.tokens(w)) for w in (
    "keep going", "keep taking", "continue", "ongoing", "always", "daily", "hamesha", "jari", "chalu",
    "लगातार", "हमेशा", "चालू", "सुरू", "চালিয়ে", "সবসময়")]
# Short answers to the food question; full phrases come from the shared food table.
_FOOD_SHORT = {fold(w): v for v, words in {
    "before": ("pehle", "pahle", "before", "पहले", "आधी", "আগে"),
    "after": ("baad", "bad", "after", "बाद", "नंतर", "পরে"),
    "with": ("saath", "sath", "with", "साथ", "सोबत", "সাথে"),
    "empty_stomach": ("khali", "empty", "खाली", "খালি"),
}.items() for w in words}
_FOOD_PHRASES = sorted(((tuple(rules.tokens(p)), v) for v, ps in vocab.FOOD_PHRASES.items() for p in ps),
                       key=lambda pair: -len(pair[0]))
_PATTERN = re.compile(r"(?<!\d)([01])-([01])-([01])(?!\d)")
_PATTERN_SLOTS = ("morning", "afternoon", "night")


def _blocked(item):
    """Fields a photo and the voice disagree on; they are left for the doctor, not asked."""
    return {c["field"] for c in item.get("conflicts") or []}


def missing(item) -> list:
    """The fields of one item still empty, in asking order. Special and as-needed items ask nothing."""
    if item.get("special") or item.get("as_needed"):
        return []
    flags, blocked = item.get("flags") or [], _blocked(item)
    out = []
    from_photo = (item.get("provenance") or {}).get("item") in ("photo", "both")
    if ("name_unmatched" in flags or "name_ambiguous" in flags) and not from_photo:
        out.append("name")
    if (item.get("amount") is None or "unit_missing" in flags) and not blocked & {"amount", "unit"}:
        out.append("amount")
    if not fusion._slot_set(item) and "slots" not in blocked:
        out.append("times")
    # A prescription photo with no food line had none written, so only voice items are asked.
    if not item.get("food") and "food" not in blocked and not from_photo:
        out.append("food")
    if item.get("duration_days") is None and not item.get("continue") and "duration_days" not in blocked:
        out.append("days")
    return out


def blocking(item) -> list:
    """What stops reminders for this item: the fields it still lacks, minus the days (ongoing is allowed)."""
    gaps = [f for f in missing(item) if f in ("amount", "times")]
    return (["name"] if "name_ambiguous" in (item.get("flags") or []) else []) + gaps


def next_question(items, asked):
    """(index, field) of the first unasked gap of the first incomplete item, or None."""
    for n, item in enumerate(items):
        for field in missing(item):
            if f"{n}:{field}" not in asked:
                return n, field
    return None


def key(index, field):
    return f"{index}:{field}"


def question(item, field):
    """(reply id, fields) that asks for this field."""
    if field == "name" and item.get("match_options") and "name_ambiguous" in (item.get("flags") or []):
        return "rx.ask_name_options", {"item": item, "options": item["match_options"]}
    return _QUESTION_IDS[field], {"item": item}


def english(item, field):
    """The question in English, so the model reads a short answer for the right medicine and field."""
    return _ENGLISH[field].format(name=sentences.display_name(item))


def fix_unit(item):
    """A bare amount of a tablet or capsule drug gets that unit, so it can be counted."""
    if (item.get("amount") is not None and not item.get("unit") and item.get("form") in UNIT_FORMS
            and "unit" not in _blocked(item)):
        item["unit"], item["unit_source"] = item["form"], "list"
    return item


def refresh(item):
    """Recompute the flags after a change and fill the unit from the drug list when it can be."""
    names = [f for f in item.get("flags") or [] if f in ("name_unmatched", "name_ambiguous")]
    fusion._set_flags(item)
    item["flags"] += names
    fix_unit(item)
    flags = item["flags"]
    if item.get("unit"):
        item["flags"] = [f for f in flags if f != "unit_missing"]
    elif item.get("amount") is not None and "unit_missing" not in flags:
        flags.append("unit_missing")
    return item


def _number(tok, lang):
    return rules.parse_number(tok, lang)


def read_answer(text, lang, field) -> dict:
    """Fields found in a spoken answer by rules: amount, unit, slots, duration_days, continue.

    A bare number belongs to the field asked about; other numbers need a word next to them."""
    toks = rules.tokens(text)
    nums = {i: v for i, t in enumerate(toks) if (v := _number(t, lang)) is not None}
    used, out = set(), {}
    for i, v in nums.items():
        after = toks[i + 1] if i + 1 < len(toks) else ""
        if after in _DAY_WORDS and 0 < v <= _MAX_DAYS:
            out["duration_days"] = int(v)
        elif after in _WEEK_WORDS and 0 < v <= 52:
            out["duration_days"] = int(v) * 7
        elif after in _TIME_WORDS and v in dictation_ai.SLOTS_FOR_COUNT:
            out["count"] = int(v)
        elif fusion.normalise_unit(after) and 0 < v <= _MAX_AMOUNT:
            out["amount"], out["unit"] = v, fusion.normalise_unit(after)
        else:
            continue
        used.add(i)
    for tok in toks:
        if tok in _COUNT_WORDS:
            out["count"] = _COUNT_WORDS[tok]
    marks = _PATTERN.search(text or "")
    if marks:
        out["slots"] = [s for s, on in zip(_PATTERN_SLOTS, marks.groups()) if on == "1"]
    elif rules.slots_in(toks):
        out["slots"] = rules.slots_in(toks)
    elif "count" in out:
        out["slots"] = list(dictation_ai.SLOTS_FOR_COUNT[out.pop("count")])
    out.pop("count", None)
    if rules._has(toks, _CONTINUE):
        out["continue"] = True
    food = next((v for p, v in _FOOD_PHRASES if rules._has(toks, [p])), None)
    if food is None and field == "food":
        food = next((_FOOD_SHORT[t] for t in toks if t in _FOOD_SHORT), None)
    if food:
        out["food"] = food
    rest = [v for i, v in nums.items() if i not in used]
    if rest and not out.get("slots") and field == "times" and int(rest[0]) in dictation_ai.SLOTS_FOR_COUNT:
        out["slots"] = list(dictation_ai.SLOTS_FOR_COUNT[int(rest[0])])
    elif rest and field == "days" and "duration_days" not in out and not out.get("continue") \
            and 0 < rest[0] <= _MAX_DAYS:
        out["duration_days"] = int(rest[0])
    elif rest and field == "amount" and "amount" not in out and 0 < rest[0] <= _MAX_AMOUNT:
        out["amount"] = rest[0]
    return out


def _with_changes(item, found):
    out = copy.deepcopy(item)
    prov = out.setdefault("provenance", {"item": "voice"})
    if "amount" in found:
        out["amount"] = found["amount"]
        prov["amount"] = "voice"
        if found.get("unit"):
            out["unit"], out["unit_source"] = found["unit"], "said"
            out["form"] = out.get("form") or fusion.UNIT_TO_FORM.get(found["unit"])
    if "slots" in found:
        out["slots"] = {k: k in found["slots"] for k in out["slots"]}
        prov["slots"] = "voice"
    if "duration_days" in found:
        out["duration_days"], out["continue"] = found["duration_days"], False
        prov["duration_days"] = "voice"
    elif found.get("continue"):
        out["continue"], out["duration_days"] = True, None
    if found.get("food"):
        out["food"] = found["food"]
        prov["food"] = "voice"
    return refresh(out)


def _named(item, text, drugs):
    """The item with the name the patient said, matched to the drug list again."""
    new = fusion._photo_item(item["n"], {"name": text.strip()[:60]}, drugs)
    changed = ["name"] + (["strength"] if new.get("strength") and new["strength"] != item.get("strength") else [])
    return dictation_ai._patch(item, new, changed)


def apply_rules(items, index, field, text, lang, drugs):
    """The items with the answer read by rules for the asked field, or None when nothing was understood."""
    out = [copy.deepcopy(i) for i in items]
    if field == "name":
        if not rules.tokens(text):
            return None
        out[index] = refresh(_named(out[index], text, drugs))
        return out
    found = read_answer(text, lang, field)
    if not found:
        return None
    out[index] = _with_changes(out[index], found)
    return out


def _dose_ok(item):
    unit = item.get("unit") or item.get("form")
    return item.get("amount") is None or unit not in UNIT_FORMS or 0 < item["amount"] <= _MAX_UNIT_DOSE


def _same(a, b):
    key = lambda i: fold(i.get("name_matched") or i.get("name_core") or "")
    return key(a) and key(a) == key(b)


def fill_gaps(old_items, new_items):
    """Take from a model reading only what fills a field still missing; set values never change here."""
    out, changed = [], False
    for pos, old in enumerate(old_items):
        new = next((n for n in new_items if _same(old, n)), None)
        if new is None and len(new_items) == len(old_items):
            new = new_items[pos]
        merged = copy.deepcopy(old)
        gaps = set(missing(old)) if new else set()
        prov = merged.setdefault("provenance", {"item": "voice"})
        if "name" in gaps and new.get("name_matched"):
            merged.update({k: copy.deepcopy(new.get(k)) for k in _NAME_KEYS})
            merged["strength"] = merged.get("strength") or new.get("strength")
            merged["flags"] = [f for f in merged.get("flags") or [] if f not in ("name_unmatched", "name_ambiguous")]
            prov["name"] = "voice"
        if "amount" in gaps and new.get("amount") is not None and _dose_ok(new):
            for k in ("amount", "unit", "unit_source"):
                merged[k] = new.get(k)
            merged["form"] = merged.get("form") or new.get("form")
            prov["amount"] = "voice"
        if "times" in gaps and fusion._slot_set(new):
            merged["slots"] = copy.deepcopy(new["slots"])
            prov["slots"] = "voice"
        if "food" in gaps and new.get("food"):
            merged["food"] = new["food"]
            prov["food"] = "voice"
        if "days" in gaps and (new.get("duration_days") or new.get("continue")):
            merged["duration_days"], merged["continue"] = new.get("duration_days"), bool(new.get("continue"))
            prov["duration_days"] = "voice"
        changed = changed or merged != old
        out.append(refresh(merged))
    return out if changed else None
