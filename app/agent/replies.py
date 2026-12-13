"""Reply builder. Every fact line comes from app/patterns/agent/{lang}.json and the sentence helpers."""
import json
import pathlib
import unicodedata

from app.domain import schedule
from app import sentences
from app.sentences import LANGUAGES

_SLOTS = ("morning", "afternoon", "evening", "night")
_DIR = pathlib.Path(__file__).resolve().parent.parent / "patterns" / "agent"

# Fields each reply id needs. Lists: items (reader items), entries ({item, days}).
_REQUIRED = {
    "what_now.due": ("items",),
    "what_now.next": ("slot", "items"),
    "what_now.then": ("slot", "items"),
    "what_now.nothing_today": (),
    "day.header": (),
    "day.slot": ("slot", "items"),
    "dose.confirm_prompt": ("items",),
    "dose.logged": (),
    "dose.not_taken": (),
    "dose.ask_retro": ("slot", "items"),
    "dose.nothing_pending": (),
    "regimen.speak_now": (),
    "regimen.take_photo": (),
    "regimen.opening_camera": (),
    "regimen.readback": ("item",),
    "regimen.conflict": ("item",),
    "regimen.photo_only": ("item",),
    "regimen.ask_doctor": ("item",),
    "regimen.confirm_prompt": (),
    "regimen.saved": (),
    "regimen.cancelled": (),
    "regimen.what_to_change": (),
    "regimen.still_missing": ("item", "missing"),
    "rx.ask_name": ("item",),
    "rx.ask_name_options": ("item", "options"),
    "rx.ask_amount": ("item",),
    "rx.ask_times": ("item",),
    "rx.ask_days": ("item",),
    "rx.ask_food": ("item",),
    "stock.take_pack_photo": (),
    "stock.ask_count": (),
    "stock.readback": ("item", "count"),
    "stock.saved": ("item", "count"),
    "stock.ask_rest": ("items",),
    "stock.status": ("entries",),
    "stock.not_counted": ("item",),
    "stock.no_match": (),
    "stock.ask_home": (),
    "stock.ask_add": (),
    "stock.skipped": (),
    "stock.ask_strip_size": ("item",),
    "stock.not_caught": (),
    "stock.readback_line": ("item", "count"),
    "stock.readback_add_line": ("item", "count"),
    "stock.confirm_prompt": (),
    "flow.hold": (),
    "adherence.summary": ("days", "taken", "missed", "not_confirmed"),
    "notify.well_sent": (),
    "notify.urgent_sent": (),
    "notify.well_limit": (),
    "notify.already_sent": (),
    "notify.ask_what": (),
    "medicine_time.confirm_prompt": ("item", "slot", "time"),
    "medicine_time.changed": ("item", "slot", "time"),
    "medicine_time.which_slot": ("item",),
    "medicine_time.which_med": ("items",),
    "medicine_time.outside": ("item", "slot", "time"),
    "medicine_time.not_in_slot": ("slot", "period", "time"),
    "slot.time_changed": ("slot", "time"),
    "slot.confirm_prompt": ("slot", "time"),
    "confirm.ask_again": (),
    "confirm.expired": (),
    "help": (),
    "not_understood": (),
    "not_allowed": (),
    "ocr.failed": (),
    "pair.code_shown": ("code",),
    "rx.duration_not_said": ("item",),
    "stop.confirm_prompt": ("item",),
    "stop.done": ("item",),
    "alert.missed_doses": ("missed", "not_confirmed"),
    "alert.low_stock": (),
    "alert.doing_well": (),
    "alert.unwell": (),
    "alert.medicine_out": (),
    "alert.medicine_out_named": ("item",),
    "alert.need_help": (),
    "alert.words": ("words",),
    "answer.ask_doctor": (),
    "answer.offer_family": (),
    "answer.which_medicine": (),
}


def _load():
    out = {}
    for lang in LANGUAGES:
        with open(_DIR / f"{lang}.json", encoding="utf-8") as fh:
            out[lang] = json.load(fh)
    return out


_P = _load()


def all_ids():
    return set(_REQUIRED)


def _nfc(line):
    return unicodedata.normalize("NFC", line)


def _agent(lang):
    if lang not in _P:
        raise ValueError(f"unknown language: {lang!r}")
    return _P[lang]


def _name(item):
    name = sentences.display_name(item)
    if not name:
        raise ValueError("item has no name")
    return name


def _slot(a, slot):
    if slot not in _SLOTS:
        raise ValueError(f"unknown slot: {slot!r}")
    return a["slot_names"][slot]


def _num(lang, value):
    return sentences._digits(value)


def dose_lines(item, lang):
    """Fact lines for one medicine: its name and dose, its own time if `at_time` is set, then the food rule."""
    a = _agent(lang)
    name = _name(item)
    dose = sentences.dose_phrase(item, lang)
    out = [a["dose_line"].format(name=name, dose=dose) if dose else a["name_only"].format(name=name)]
    if item.get("at_time"):
        out.append(a["at_time"].format(time=spoken_time(lang, item["at_time"])))
    food = item.get("food")
    if food and "food" not in (item.get("not_said") or []):
        out.append(sentences._cap(sentences._pat(lang)["food"][food]))
    return out


def _value(lang, field, value):
    a = _agent(lang)
    if value in (None, "", [], {}):
        return a["none"]
    if field == "slots":
        return sentences._times(sentences._pat(lang), {"slots": value}) or a["none"]
    if field == "food":
        text = sentences._pat(lang)["food"].get(value, str(value)).rstrip(".।")
        return text[:1].lower() + text[1:] if lang == "en" else text
    if field == "amount":
        return sentences._digits(value)
    return str(value)


def _conflict(a, lang, f):
    item = f["item"]
    out = [a["head"].format(name=_name(item))]
    labels = _agent(lang)["fields"]
    for c in item.get("conflicts") or []:
        out.append(a["field"].format(field=labels.get(c["field"], c["field"]),
                                     voice=_value(lang, c["field"], c.get("voice")),
                                     photo=_value(lang, c["field"], c.get("photo"))))
    out.append(a["tail"])
    return out


def _stock_status(a, lang, f):
    out = []
    for e in f["entries"]:
        name = _name(e["item"])
        if e.get("unknown"):
            out.append(a["unknown"].format(name=name))
        elif e.get("days") is None:
            out.append(a["not_counted"].format(name=name))
        else:
            out.append(a["entry"].format(name=name, days=_num(lang, e["days"])))
    return out or [a["empty"]]


def _join(parts, word):
    """"a, b or c" with the language's own joining word."""
    return parts[0] if len(parts) < 2 else f"{', '.join(parts[:-1])} {word} {parts[-1]}"


_DAY_PARTS = {
    "hi": (("morning", "सुबह"), ("afternoon", "दोपहर"), ("evening", "शाम"), ("night", "रात")),
    "mr": (("morning", "सकाळी"), ("afternoon", "दुपारी"), ("evening", "संध्याकाळी"), ("night", "रात्री")),
    "bn": (("morning", "সকাল"), ("afternoon", "দুপুর"), ("evening", "বিকেল"), ("night", "রাত")),
}


def _slot_when(lang, slot):
    """The period as 'at night' where the language needs that form (Marathi रात्री), else its plain name."""
    return dict(_DAY_PARTS["mr"])[slot] if lang == "mr" else _slot(_agent(lang), slot)


def spoken_time(lang, hhmm, part=True):
    """'14:05' as people say it: '2:05 PM' in English, the part of day and 12 hour time otherwise."""
    try:
        hour, minute = (int(p) for p in str(hhmm).split(":"))
    except ValueError:
        return str(hhmm)
    twelve = f"{hour % 12 or 12}:{minute:02d}"
    if lang not in _DAY_PARTS:
        return f"{twelve} {'AM' if hour < 12 else 'PM'}"
    if not part:
        return twelve
    words = dict(_DAY_PARTS[lang])
    return f"{words[schedule.period_of(f'{hour:02d}:00')]} {twelve}"


def _with_items(head, items, lang, tail=None):
    out = [head]
    for item in items:
        out.extend(dose_lines(item, lang))
    if tail:
        out.append(tail)
    return out


def _compose(rid, a, lang, f):
    if rid == "what_now.due":
        return _with_items(a["head"], f["items"], lang)
    if rid == "what_now.then":
        return _with_items(a["head"].format(slot=_slot_when(lang, f["slot"])), f["items"], lang)
    if rid == "what_now.next":
        return _with_items(a["head"].format(slot=_slot_when(lang, f["slot"])), f["items"], lang)
    if rid == "day.slot":
        slot = _slot(_agent(lang), f["slot"])
        if not f["items"]:
            return [a["empty"].format(slot=slot)]
        return _with_items(a["head"].format(slot=slot), f["items"], lang)
    if rid == "dose.confirm_prompt":
        return _with_items(a["head"], f["items"], lang, a["tail"])
    if rid == "dose.ask_retro":
        head = a["head"].format(slot=_slot(_agent(lang), f["slot"]))
        return _with_items(head, f["items"], lang, a["tail"])
    if rid == "regimen.readback":
        return [" ".join(sentences.medicine_lines(f["item"], lang))]
    if rid == "regimen.still_missing":
        what = _join([a["what"][m] for m in f["missing"]], a["join"])
        return [a["line"].format(name=_name(f["item"]), what=what)]
    if rid == "rx.ask_name_options":
        return [a["line"].format(options=_join(f["options"], a["join"]))]
    if rid == "regimen.conflict":
        return _conflict(a, lang, f)
    if rid == "stock.readback":
        out = [a["line"].format(name=_name(f["item"]), count=_num(lang, f["count"]))]
        if f.get("expiry"):
            out.append(a["expiry"].format(expiry=f["expiry"]))
        out.append(a["tail"])
        return out
    if rid in ("stock.readback_line", "stock.readback_add_line"):
        out = [a["line"].format(name=_name(f["item"]), count=_num(lang, f["count"]))]
        if f.get("expiry"):
            out.append(a["expiry"].format(expiry=f["expiry"]))
        return out
    if rid == "stock.saved":
        return [a.format(name=_name(f["item"]), count=_num(lang, f["count"]))]
    if rid == "stock.ask_rest":
        return [a.format(names=_join([_name(i) for i in f["items"]], _agent(lang)["replies"]["regimen.still_missing"]["join"]))]
    if rid == "stock.status":
        return _stock_status(a, lang, f)
    if rid == "adherence.summary":
        return [a.format(days=_num(lang, f["days"]), taken=_num(lang, f["taken"]),
                         missed=_num(lang, f["missed"]), not_confirmed=_num(lang, f["not_confirmed"]))]
    if rid == "alert.missed_doses":
        return [a.format(missed=_num(lang, f["missed"]), not_confirmed=_num(lang, f["not_confirmed"]))]
    if rid == "alert.words":
        return [a.format(words=f["words"])]
    if rid == "medicine_time.which_med":
        return [a["line"].format(names=_join([_name(i) for i in f["items"]], a["or"]))]
    if rid == "medicine_time.not_in_slot":
        names = _agent(lang)
        return [a.format(slot=_slot(names, f["slot"]), period=_slot(names, f["period"]),
                         time=spoken_time(lang, f["time"], False))]
    if rid == "medicine_time.outside":
        # The line names the period itself, so the time is said without it.
        return [a.format(name=_name(f["item"]), slot=_slot(_agent(lang), f["slot"]), time=spoken_time(lang, f["time"], False))]
    if rid in ("medicine_time.confirm_prompt", "medicine_time.changed"):
        return [a.format(name=_name(f["item"]), slot=_slot(_agent(lang), f["slot"]), time=spoken_time(lang, f["time"]))]
    if rid in ("slot.time_changed", "slot.confirm_prompt"):
        return [a.format(slot=_slot(_agent(lang), f["slot"]), time=spoken_time(lang, f["time"]))]
    if rid == "pair.code_shown":
        return [a.format(code=" ".join(str(f["code"])))]
    if "item" in f:
        return [a.format(name=_name(f["item"]))]
    return [a]


def build(reply_id, lang, **fields):
    """Fact lines for a reply id; raises ValueError for an unknown id or a missing field."""
    if reply_id not in _REQUIRED:
        raise ValueError(f"unknown reply id: {reply_id!r}")
    missing = [k for k in _REQUIRED[reply_id] if k not in fields]
    if missing:
        raise ValueError(f"{reply_id}: missing field {missing[0]!r}")
    a = _agent(lang)["replies"][reply_id]
    return [_nfc(line) for line in _compose(reply_id, a, lang, fields)]
