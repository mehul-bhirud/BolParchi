"""Read a spoken prescription with the agent model: translate to English, then list each medicine as said.

The model only extracts fields. Names are matched to the drug list, missing fields are flagged,
and everything is read back from fixed patterns before a spoken yes saves it.
"""
import json
import logging

import httpx

from app import openrouter
from app.ocr import fusion
from app.ocr.schemas import PRESCRIPTION_SCHEMA, errors

log = logging.getLogger(__name__)

TIMEOUT = httpx.Timeout(6.0, connect=2.0)
MAX_TOKENS = 700

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["english", "medicines"],
    "properties": {
        "english": {"type": "string"},
        "medicines": PRESCRIPTION_SCHEMA["properties"]["medicines"],
    },
}

PROMPT = (
    "A patient or doctor is dictating a prescription. The speech may be Hindi, Marathi, Bengali, English "
    "or a mix, transcribed by speech recognition. First translate everything said into plain English in "
    "`english`. Then list each medicine that was named: the name as said, written in Latin letters "
    "(for example Pan, Dolo, Glycomet, Paracetamol); the strength (for example \"40\" or \"650 mg\"); how "
    "many to take each time; the unit (tablet, capsule, ml, spoon, drops, puff, application, or null); "
    "the times of day that were said (morning, afternoon, evening, night, bedtime); before, after or with "
    "food; the number of days; and a short note for anything else (for example \"twice a day\" or "
    "\"when needed\"). Only use what was said. Never guess or add a medicine, dose, time or day count. "
    "If only a count per day was said without times of day, leave the times empty and put the count in "
    "the note. Skip anything that is not a medicine. Return JSON that matches the schema."
)


def read(settings, transcript: str, drugs: list, client=None) -> list | None:
    """Medicine items from a dictation, or None when the model call or its reply fails."""
    if not settings.openrouter_api_key or not (transcript or "").strip():
        return None
    payload = {
        "model": settings.agent_model,
        "messages": [{"role": "system", "content": PROMPT},
                     {"role": "user", "content": transcript.strip()[:2000]}],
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
    meds = [m for m in obj["medicines"] if (m.get("name") or "").strip()]
    return [fusion._photo_item(n, med, drugs) for n, med in enumerate(meds, start=1)]
