"""Spoken prescriptions read by the agent model: fields as said, names matched to the drug list, failures fall back."""
import json
from pathlib import Path

import httpx
import pytest

from app.agent import dictation_ai
from app.matching import load_drugs
from tests.llm_support import client_for, settings

DRUGS = load_drugs(Path("app/data/drugs.csv"))
SAID = "मेरे को doctor ने दवाई दी है Pan 40 दिन में 2 बार खाने से पहले और खाने के बाद Paracetamol"


def med(name, **kw):
    return {"name": name, "strength": None, "amount": None, "unit": None, "slots": [], "food": None,
            "duration_days": None, "notes": None, **kw}


def reply(obj, finish="stop"):
    return {"choices": [{"message": {"role": "assistant", "content": json.dumps(obj)}, "finish_reason": finish}]}


def test_mixed_language_dictation_becomes_matched_items_with_missing_fields_flagged():
    body = reply({"english": "Pan 40 twice a day before food, Paracetamol after food",
                  "medicines": [med("Pan", strength="40", food="before", notes="twice a day"),
                                med("Paracetamol", food="after"), med("")]})
    client, seen = client_for(body)
    items = dictation_ai.read(settings(), SAID, DRUGS, client=client)
    assert items[0]["name_matched"] is not None
    # A bare generic like Paracetamol has several brands, so the read-back asks which one.
    assert "name_ambiguous" in items[1]["flags"]
    assert items[0]["food"] == "before" and "timing_missing" in items[0]["flags"]
    assert seen[0]["response_format"]["json_schema"]["strict"] is True


@pytest.mark.parametrize("body,kw", [
    (reply({"english": "x", "medicines": [{"name": "Pan"}]}), {}),
    (reply({"english": "x", "medicines": []}, finish="length"), {}),
    (None, {"raises": httpx.ReadTimeout("slow")}),
])
def test_bad_or_failed_replies_return_none_so_the_rules_reader_runs(body, kw):
    client, _ = client_for(body, **kw)
    assert dictation_ai.read(settings(), SAID, DRUGS, client=client) is None
