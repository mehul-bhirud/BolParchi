"""Read how much of each open medicine a patient says they have at home.

The model only extracts what was said. Counts are checked locally and read back before a yes saves them.
"""
import json
import logging

import httpx

from app import openrouter
from app.agent import rules
from app.ocr.schemas import errors

log = logging.getLogger(__name__)

TIMEOUT = httpx.Timeout(5.0, connect=2.0)
MAX_TOKENS = 300
MAX_COUNT = 5000
MAX_STRIP = 500
UNITS = ["tablet", "capsule", "strip", "pack"]
_PACK_WORDS = {t for w in ("strip", "strips", "pack", "packs", "packet", "packets", "patta", "patte", "पत्ता",
                           "पत्ते", "पत्ती", "पट्टी", "पट्ट्या", "पैक", "पाकीट", "पाकिट", "स्ट्रिप", "পাতা",
                           "প্যাকেট") for t in rules.tokens(w)}
_UNIT_WORDS = {t for w in ("tablet", "tablets", "capsule", "capsules", "goli", "goliyan", "गोली", "गोलियां",
                           "गोलियाँ", "गोळ्या", "ক্যাপসুল", "ট্যাবলেট", "বড়ি") for t in rules.tokens(w)}

PROMPT = (
    "A patient says how much of each medicine they have at home. The speech may be Hindi, Marathi, Bengali, "
    "English or a mix, transcribed by speech recognition. For each listed medicine that was mentioned, give "
    "its id, the number said (count), the unit said (tablet, capsule, strip or pack, or null if no unit was "
    "said) and how many tablets are in one strip if that was said (else null). Set skip to true if the "
    "patient says they do not know or want to skip. Only use what was said. Never guess a count, a unit or a "
    "strip size, and leave out medicines that were not mentioned. Return JSON that matches the schema."
)


def _schema(ids):
    number = {"anyOf": [{"type": "number"}, {"type": "null"}]}
    entry = {
        "type": "object", "additionalProperties": False,
        "required": ["medicine_id", "count", "unit", "units_per_strip"],
        "properties": {
            "medicine_id": {"type": "string", "enum": list(ids)},
            "count": number,
            "unit": {"anyOf": [{"type": "string", "enum": UNITS}, {"type": "null"}]},
            "units_per_strip": number,
        },
    }
    return {"type": "object", "additionalProperties": False, "required": ["skip", "medicines"],
            "properties": {"skip": {"type": "boolean"}, "medicines": {"type": "array", "items": entry}}}


def name_of(row):
    item = row.get("item") or {}
    return row.get("brand") or item.get("name_heard") or item.get("name_core") or "medicine"


def _clean(entries):
    """Entries with a sane count, one per medicine, units_per_strip kept only up to MAX_STRIP."""
    out, seen = [], set()
    for e in entries:
        count, per = e.get("count"), e.get("units_per_strip")
        if e["medicine_id"] in seen or count is None or not 0 < count <= MAX_COUNT:
            continue
        seen.add(e["medicine_id"])
        out.append({"medicine_id": e["medicine_id"], "count": float(count), "unit": e.get("unit"),
                    "units_per_strip": float(per) if per and 0 < per <= MAX_STRIP else None})
    return out


def read(settings, transcript: str, rows: list, client=None) -> dict | None:
    """{"skip", "entries"} from the speech, or None when the model call or its reply fails."""
    if not settings.openrouter_api_key or not (transcript or "").strip() or not rows:
        return None
    schema = _schema([r["id"] for r in rows])
    listing = "\n".join(f"{r['id']}: {name_of(r)}" for r in rows)
    payload = {
        "model": settings.agent_model,
        "messages": [{"role": "system", "content": PROMPT},
                     {"role": "user", "content": f"Medicines:\n{listing}\n\nSaid: {transcript.strip()[:1000]}"}],
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "stock", "strict": True, "schema": schema}},
        "provider": {"require_parameters": True},
        "reasoning": {"enabled": False},
        "max_tokens": MAX_TOKENS,
    }
    try:
        message = openrouter.chat(settings.openrouter_api_key, settings.openrouter_base_url, payload,
                                  client=client, timeout=TIMEOUT)
        obj = json.loads(message.get("content") or "")
    except (openrouter.OpenRouterError, TypeError, ValueError) as e:
        log.warning("stock read failed: %s", type(e).__name__)
        return None
    if message.get("finish_reason") == "length" or errors(schema, obj):
        log.warning("stock reply missed the schema")
        return None
    return {"skip": obj["skip"], "entries": _clean(obj["medicines"])}


def _unit_after(toks, i):
    for tok in toks[i + 1:i + 3]:
        if tok in _PACK_WORDS:
            return "strip"
        if tok in _UNIT_WORDS:
            return "tablet"
    return None


def fallback(text: str, rows: list, lang: str) -> dict:
    """Counts by rules: one open medicine takes the first number; several take the number nearest each name."""
    toks = rules.tokens(text or "")
    numbers = [(i, v) for i, t in enumerate(toks) if (v := rules.parse_number(t, lang)) and 0 < v <= MAX_COUNT]
    picks = {}
    if len(rows) == 1 and numbers:
        picks[rows[0]["id"]] = numbers[0]
    elif len(rows) > 1:
        spans = []
        for row in rows:
            for name in sorted(rules._name_tokens(row), key=len, reverse=True):
                at = next((i for i in range(len(toks) - len(name) + 1) if tuple(toks[i:i + len(name)]) == name), None)
                if at is not None:
                    spans.append((row["id"], at, at + len(name)))
                    break
        for i, v in numbers:
            near = min(spans, key=lambda s: (s[1] - i if i < s[1] else i - s[2] + 1, i < s[1]), default=None)
            if near and near[0] not in picks:
                picks[near[0]] = (i, v)
    entries = [{"medicine_id": mid, "count": v, "unit": _unit_after(toks, i), "units_per_strip": None}
               for mid, (i, v) in picks.items()]
    return {"skip": False, "entries": entries}
