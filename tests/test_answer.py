"""Structured answer call through a fake OpenRouter transport: strict request, parsing and fallbacks."""
import json

import httpx
import pytest

from app.agent import answer as answer_mod, facts, rules
from tests.llm_support import MEDS, client_for, settings

ASK = "what is Pan for"
FACTS = {"m-pan-1": facts.ids_for(["Pantoprazole"])}
GOOD = {"action": None, "free_text": "Happy to help.", "fact_ids": ["pantoprazole.uses"],
        "medicine_refs": ["m-pan-1"], "clinical": True}


def reply(obj, finish="stop", content=None):
    text = json.dumps(obj) if content is None else content
    return {"choices": [{"message": {"role": "assistant", "content": text}, "finish_reason": finish}]}


def run(body, text=ASK, role="patient", **kw):
    client, seen = client_for(body, **kw)
    sig = rules.signals(text, "en", role, MEDS)
    return answer_mod.answer(settings(), text, role, "en", MEDS, sig, {"turns": []}, FACTS, client=client), seen


def test_valid_answer_is_returned_as_sent():
    result, _ = run(reply(GOOD))
    assert result == GOOD


def test_request_carries_strict_schema_reasoning_off_and_require_parameters():
    _, seen = run(reply(GOOD))
    body = seen[0]
    fmt = body["response_format"]
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
    schema = fmt["json_schema"]["schema"]
    assert schema["additionalProperties"] is False and set(schema["required"]) == set(schema["properties"])
    action = schema["properties"]["action"]["anyOf"][0]
    assert action["additionalProperties"] is False and set(action["required"]) == set(action["properties"])
    assert schema["properties"]["medicine_refs"]["items"]["enum"] == ["m-pan-1", "m-dolo-2"]
    assert schema["properties"]["fact_ids"]["items"]["enum"] == FACTS["m-pan-1"]
    assert body["provider"] == {"require_parameters": True}
    assert body["reasoning"] == {"enabled": False} and body["max_tokens"] == 300 and "tools" not in body


def test_guardian_schema_omits_tools_the_role_may_not_use():
    _, seen = run(reply(GOOD), role="guardian")
    tools = seen[0]["response_format"]["json_schema"]["schema"]["properties"]["action"]["anyOf"][0]
    assert "log_dose" not in tools["properties"]["tool"]["enum"]


@pytest.mark.parametrize("bad", [
    {**GOOD, "extra": 1},
    {**GOOD, "clinical": "yes"},
    {**GOOD, "free_text": 5},
    {**GOOD, "action": {"tool": "log_dose", "medicine_ids": [], "slot": "dawn", "time": None,
                        "taken": True, "kind": None}},
    {**GOOD, "action": {"tool": "set_slot_time", "medicine_ids": [], "slot": "night", "time": "25:99",
                        "taken": None, "kind": None}},
    {**GOOD, "action": {"tool": "what_now"}},
])
def test_schema_misses_fall_back_to_the_rules(bad):
    result, _ = run(reply(bad))
    assert result["free_text"] is None and result["fact_ids"] == [] and result["clinical"] is False
    assert result["action"]["tool"] == rules.route(ASK, "en", "patient", MEDS)["tool"]


@pytest.mark.parametrize("extra", [
    {"fact_ids": ["pantoprazole.uses", "metformin.uses"]},
    {"medicine_refs": ["m-pan-1", "Pan 40", "Paracetamol"]},
    {"action": {"tool": "start_prescription", "medicine_ids": ["Pan 40"], "slot": None, "time": None,
                "taken": None, "kind": None}},
])
def test_unknown_references_are_dropped_and_the_answer_kept(extra):
    result, _ = run(reply({**GOOD, **extra}))
    assert result["fact_ids"] == [f for f in result["fact_ids"] if f in FACTS["m-pan-1"]]
    assert result["medicine_refs"] in (["m-pan-1"], [])
    assert result["free_text"] == "Happy to help."
    if "action" in extra:
        assert result["action"]["tool"] == "start_prescription" and result["action"]["medicine_ids"] == []


@pytest.mark.parametrize("body,kwargs", [
    (None, {"raises": httpx.ReadTimeout("slow")}),
    (None, {"raises": httpx.ConnectError("down")}),
    ({"error": {}}, {"status": 429}),
    (reply(GOOD, finish="length"), {}),
    (reply(GOOD, content=json.dumps(GOOD)[:40]), {}),
])
def test_timeout_error_and_truncated_replies_fall_back(body, kwargs):
    result, _ = run(body, **kwargs)
    assert result["fact_ids"] == [] and result["free_text"] is None and result["clinical"] is False


def test_rules_only_request_never_calls_the_model():
    result, seen = run(reply(GOOD), text="abhi kaun si dawai")
    assert seen == [] and result["action"]["tool"] == "what_now"
