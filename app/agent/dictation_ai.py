"""Read a spoken prescription with the agent model: translate to English, then list each medicine as said.

The model only extracts fields. Names are matched to the drug list, missing fields are flagged,
and everything is read back from fixed patterns before a spoken yes saves it.
"""
import copy
import json
import logging
import re

import httpx

from app import openrouter
from app.ocr import fusion
from app.ocr.schemas import PRESCRIPTION_SCHEMA, errors

log = logging.getLogger(__name__)

TIMEOUT = httpx.Timeout(6.0, connect=2.0)
MAX_TOKENS = 700

_MEDICINES = copy.deepcopy(PRESCRIPTION_SCHEMA["properties"]["medicines"])
_MEDICINES["items"]["required"].append("times_per_day")
_MEDICINES["items"]["properties"]["times_per_day"] = {"anyOf": [{"type": "integer"}, {"type": "null"}]}

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["english", "medicines"],
    "properties": {
        "english": {"type": "string"},
        "medicines": _MEDICINES,
    },
}

# Usual Indian dose times for a count per day, used only when no times were said.
SLOTS_FOR_COUNT = {1: ["morning"], 2: ["morning", "night"], 3: ["morning", "afternoon", "night"],
                   4: ["morning", "afternoon", "evening", "night"]}

PROMPT = (
    "A patient or doctor is dictating a prescription. The speech may be Hindi, Marathi, Bengali, English "
    "or a mix, transcribed by speech recognition. First translate everything said into plain English in "
    "`english`. Then list each medicine that was named: the name as said, written in Latin letters "
    "(for example Pan, Dolo, Glycomet, Paracetamol); the strength (for example \"40\" or \"650 mg\"); how "
    "many to take each time; the unit (tablet, capsule, ml, spoon, drops, puff, application, or null); "
    "the times of day that were said (morning, afternoon, evening, night, bedtime); before, after or with "
    "food; the number of days; and a short note for anything else (for example \"twice a day\" or "
    "\"when needed\"). The strength said with a name belongs in `strength` (\"Pan 40\" is name Pan, "
    "strength 40). When a brand and its generic are both said (\"Paracetamol Dolo 650\"), put the brand in "
    "`name` and the number in `strength`. Only use what was said. Never guess or add a medicine, dose, time or day count. "
    "A dose pattern such as 1-0-1 or 0-0-1 is morning, afternoon, night in that order: put the times it "
    "marks in `slots`, never in `times_per_day`. When a plain count per day is said (\"2 baar\", "
    "\"twice a day\", \"din mein 3 time\"), put it in `times_per_day` as a whole number; a count said for "
    "\"both\" or \"all\" applies to each medicine, and so does a count said once at the end of a list "
    "(\"Pan 40 before food and Dolo 650 after food, and it is 2 times a day\") unless it is clearly tied to "
    "one medicine. Leave `times_per_day` null when no count was said, and "
    "also for \"when needed\", \"if required\" or \"up to N times\" (put those words in the note). "
    "Skip anything that is not a medicine. "
    "Return JSON that matches the schema."
)

REVISE_PROMPT = (
    "A patient was read back the medicines below and answered with a correction, spoken in Hindi, "
    "Marathi, Bengali, English or a mix, transcribed by speech recognition. First translate what the "
    "patient said into plain English in `english`. Then return the full corrected list of medicines "
    "in the schema: change only what the patient said and keep everything else exactly as it is. "
    "The patient may fix a name or strength, the amount, unit, times of day, food, days or a note, "
    "or add a medicine. A count per day goes in `times_per_day` and applies to every medicine the "
    "patient names or says \"both\" or \"all\" for. Never guess. Return JSON that matches the schema."
)

ASKED_NOTE = (
    " The patient is answering `question_asked`, a question about one medicine, so a short answer such as "
    "\"one\", \"two times\", \"5 days\" or \"Dolo\" belongs to the medicine and field asked about. "
    "One answer may also fill other fields or other medicines when the patient says so."
)

_NO_FILL = re.compile(r"\b(when needed|as needed|if needed|if required|when required|up to|upto|sos|prn)\b"
                      r"|\b[01]-[01]-[01]\b|\bjab\b|\bzarurat\b|\bzaroorat\b", re.I)
_NAME_KEYS = ("name_heard", "name_core", "name_matched", "generic", "match_status", "match_options")
_NAME_FLAGS = ("name_unmatched", "name_ambiguous")


def _ask(settings, system: str, user: str, client) -> list | None:
    """One strict-schema call; the model's medicine list, or None on any failure."""
    payload = {
        "model": settings.agent_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "dictation", "strict": True, "schema": SCHEMA}},
        "provider": {"require_parameters": True},
        "reasoning": {"enabled": False},
        "max_tokens": MAX_TOKENS,
    }
    try:
        message = openrouter.chat(settings.openrouter_api_key, settings.openrouter_base_url, payload,
                                  client=client, timeout=TIMEOUT)
        obj = json.loads(message.get("content") or "")
    except (openrouter.OpenRouterError, TypeError, ValueError) as e:
        log.warning("dictation read failed: %s", type(e).__name__)
        return None
    if message.get("finish_reason") == "length" or errors(SCHEMA, obj):
        log.warning("dictation reply missed the schema")
        return None
    return [m for m in obj["medicines"] if (m.get("name") or "").strip()]


def _items(meds: list, drugs: list) -> list:
    """Reader items for the model's medicines; a said count per day fills the times when none were said."""
    out = []
    for n, med in enumerate(meds, start=1):
        if (not med.get("slots") and med.get("times_per_day") in SLOTS_FOR_COUNT
                and not _NO_FILL.search(med.get("notes") or "")):
            med = {**med, "slots": SLOTS_FOR_COUNT[med["times_per_day"]]}
        out.append(fusion._photo_item(n, med, drugs))
    return out


def read(settings, transcript: str, drugs: list, client=None) -> list | None:
    """Medicine items from a dictation, or None when the model call or its reply fails."""
    if not settings.openrouter_api_key or not (transcript or "").strip():
        return None
    meds = _ask(settings, PROMPT, transcript.strip()[:2000], client)
    return None if meds is None else _items(meds, drugs)


def _compact(item: dict) -> dict:
    """The fields a patient can change, in plain form."""
    return {"name": item.get("name_core") or item.get("name_heard"), "strength": item.get("strength"),
            "amount": item.get("amount"), "unit": item.get("unit"),
            "slots": sorted(fusion._slot_set(item)), "food": item.get("food"),
            "duration_days": item.get("duration_days"), "notes": item.get("notes")}


def _same(field: str, a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if field == "name":
        return fusion.fold(str(a)) == fusion.fold(str(b))
    if field in ("strength", "unit", "amount"):
        return fusion._agree(field, a, b)
    return a == b


def _changed(old: dict, new: dict) -> list:
    a, b = _compact(old), _compact(new)
    return [f for f in a if not _same(f, a[f], b[f])]


def _pair_up(old_items: list, new_items: list) -> dict:
    """Map new index to old index: same medicine first, then leftovers in order (a corrected name)."""
    pairs, used = {}, set()
    for j, new in enumerate(new_items):
        k = next((k for k, o in enumerate(old_items) if k not in used and fusion._pairs(o, new)), None)
        if k is not None:
            pairs[j] = k
            used.add(k)
    spare = [k for k in range(len(old_items)) if k not in used]
    for j in range(len(new_items)):
        if j not in pairs and spare:
            pairs[j] = spare.pop(0)
    return pairs


def _patch(old: dict, new: dict, changed: list) -> dict:
    """The old item with only the fields the patient changed taken from the new one."""
    out = copy.deepcopy(old)
    name_flags = [f for f in (new if "name" in changed else old)["flags"] if f in _NAME_FLAGS]
    prov = out.setdefault("provenance", {"item": "voice"})
    for field in changed:
        if field == "name":
            out.update({k: copy.deepcopy(new[k]) for k in _NAME_KEYS})
        elif field == "slots":
            out["slots"], out["bedtime"] = dict(new["slots"]), new["bedtime"]
        elif field == "unit":
            out["unit"], out["unit_source"], out["form"] = new["unit"], new["unit_source"], new["form"]
        elif field == "duration_days":
            out["duration_days"], out["continue"] = new["duration_days"], False
        else:
            out[field] = new[field]
        prov[field] = "voice"
    out["conflicts"] = [c for c in out.get("conflicts") or [] if c["field"] not in changed]
    fusion._set_flags(out)
    out["flags"] = [f for f in out["flags"] if f != "conflict" or out["conflicts"]] + name_flags
    if out["amount"] is not None and out["unit"] is None and "unit_missing" not in out["flags"]:
        out["flags"].append("unit_missing")
    return out


def revise(settings, items: list, correction: str, drugs: list, client=None, asked: str | None = None) -> list | None:
    """The list with the patient's spoken correction applied, or None when nothing changed or it failed.

    `asked` is the question the patient is answering, so a short answer is read for that medicine."""
    if not settings.openrouter_api_key or not (correction or "").strip() or not items:
        return None
    body = {"current_medicines": [_compact(i) for i in items], "patient_said": correction.strip()[:2000]}
    if asked:
        body["question_asked"] = asked
    user = json.dumps(body, ensure_ascii=False)
    meds = _ask(settings, REVISE_PROMPT + (ASKED_NOTE if asked else ""), user, client)
    if not meds or len(meds) < len(items):
        return None
    new_items = _items(meds, drugs)
    pairs = _pair_up(items, new_items)
    if len(set(pairs.values())) < len(items):
        return None
    out, any_change = [], False
    for j, new in enumerate(new_items):
        old = items[pairs[j]] if j in pairs else None
        if old is None:
            new["conflicts"], new["provenance"] = [], {"item": "voice"}
            out.append(new)
            any_change = True
            continue
        changed = _changed(old, new)
        any_change |= bool(changed)
        out.append(_patch(old, new, changed) if changed else copy.deepcopy(old))
    if not any_change:
        return None
    for n, item in enumerate(out, start=1):
        item["n"] = n
    return out
