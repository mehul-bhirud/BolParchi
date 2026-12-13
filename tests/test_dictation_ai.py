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
            "duration_days": None, "notes": None, "times_per_day": None, **kw}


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


def slots_of(item):
    return sorted(k for k, v in item["slots"].items() if v)


def test_twice_a_day_gets_morning_and_night_with_strength_kept_and_no_timing_flag():
    body = reply({"english": "Pan 40 before food and Dolo 650 after food, both twice a day",
                  "medicines": [med("Pan", strength="40", amount=1, unit="tablet", food="before", times_per_day=2),
                                med("Dolo", strength="650", amount=1, unit="tablet", food="after", times_per_day=2)]})
    client, seen = client_for(body)
    items = dictation_ai.read(settings(), SAID, DRUGS, client=client)
    assert [slots_of(i) for i in items] == [["morning", "night"]] * 2
    assert [i["strength"] for i in items] == ["40", "650"]
    assert all("timing_missing" not in i["flags"] for i in items)
    schema = seen[0]["response_format"]["json_schema"]["schema"]["properties"]["medicines"]["items"]
    assert "times_per_day" in schema["required"]


@pytest.mark.parametrize("count,expected", [
    (1, ["morning"]), (3, ["afternoon", "morning", "night"]),
    (4, ["afternoon", "evening", "morning", "night"]), (5, []), (0, [])])
def test_count_per_day_fills_the_usual_times_and_other_counts_leave_them_empty(count, expected):
    client, _ = client_for(reply({"english": "x", "medicines": [med("Pan", times_per_day=count)]}))
    item = dictation_ai.read(settings(), SAID, DRUGS, client=client)[0]
    assert slots_of(item) == expected
    assert ("timing_missing" in item["flags"]) == (not expected)


def test_times_said_win_over_the_count():
    body = reply({"english": "x", "medicines": [med("Pan", slots=["evening"], times_per_day=2)]})
    client, _ = client_for(body)
    assert slots_of(dictation_ai.read(settings(), SAID, DRUGS, client=client)[0]) == ["evening"]


@pytest.mark.parametrize("notes,expected", [
    ("when needed, up to 3 times", []), ("1-0-1", []), ("twice a day", ["morning", "night"])])
def test_count_does_not_fill_times_for_as_needed_or_dose_pattern_notes(notes, expected):
    client, _ = client_for(reply({"english": "x", "medicines": [med("Pan", times_per_day=2, notes=notes)]}))
    assert slots_of(dictation_ai.read(settings(), SAID, DRUGS, client=client)[0]) == expected
