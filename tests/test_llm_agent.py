"""LLM tool choice through a fake OpenRouter transport: mapping, strict request shape and fallbacks."""
import json

import httpx
import pytest

from app.agent import llm_agent, rules
from app.config import Settings
from tests.conftest import make_item

MEDS = [{"id": "m-pan-1", "brand": "Pan", "item": make_item(name_heard="Pan", name_core="Pan", name_matched="Pan")},
        {"id": "m-dolo-2", "brand": "Dolo", "item": make_item(name_heard="Dolo", name_core="Dolo", name_matched="Dolo")}]

LONG = "please look at my medicines and pick the right tool for me"


def settings(**kw):
    return Settings(data_dir=".", public_base_url="", clinic_name="", openrouter_api_key="k", **kw)


def call(name, args, extra_message=None):
    message = {"role": "assistant", "content": None, "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}
    message.update(extra_message or {})
    return {"choices": [{"message": message}]}


def client_for(body=None, status=200, raises=None):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        if raises:
            raise raises
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def choose(body, text=LONG, role="patient", **kw):
    client, seen = client_for(body, **kw)
    return llm_agent.choose_tool(settings(), text, role, MEDS, "en", client=client), seen


def test_tool_call_is_mapped_with_args_and_chat_line():
    result, _ = choose(call("log_dose", {"slot": "morning", "taken": True, "medicine_ids": ["m-pan-1"],
                                         "chat_line": "Well done"}), text="Pan le li subah")
    assert result == {"tool": "log_dose", "chat_line": "Well done",
                      "args": {"slot": "morning", "taken": True, "medicine_ids": ["m-pan-1"]}}


def test_log_dose_ids_the_model_guessed_are_ignored():
    guessed = call("log_dose", {"slot": None, "taken": True, "medicine_ids": ["m-dolo-2"], "chat_line": None})
    result, _ = choose(guessed, text="le li")
    assert result["tool"] == "log_dose" and result["args"] == {"taken": True}
    result, _ = choose(guessed, text="Pan le li")
    assert result["args"] == {"taken": True}


def test_null_optional_arguments_are_dropped():
    result, _ = choose(call("log_dose", {"slot": None, "taken": True, "medicine_ids": None, "chat_line": None}))
    assert result == {"tool": "log_dose", "args": {"taken": True}, "chat_line": None}


def test_request_is_strict_and_forces_one_tool():
    _, seen = choose(call("what_now", {"chat_line": None}))
    body = seen[0]
    assert body["model"] == "anthropic/claude-haiku-5.5"
    assert body["tool_choice"] == "auto" and "parallel_tool_calls" not in body
    assert body["provider"] == {"require_parameters": True}
    assert body["tools"] and all(t["type"] == "function" and t["function"]["strict"] is True
                                 and t["function"]["parameters"]["additionalProperties"] is False
                                 for t in body["tools"])
    for tool in body["tools"]:
        params = tool["function"]["parameters"]
        assert set(params["required"]) == set(params["properties"])
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert body["messages"][1]["content"] == LONG


def test_request_carries_no_medicine_name():
    _, seen = choose(call("what_now", {"chat_line": None}), text="stop the tablet")
    raw = json.dumps(seen[0])
    assert "Pan" not in raw and "Dolo" not in raw
    assert "m-pan-1" in raw


@pytest.mark.parametrize("role,absent", [("guardian", {"log_dose", "notify_guardian"}),
                                          ("patient", {"adherence_summary"})])
def test_tools_are_filtered_by_role(role, absent):
    _, seen = choose(call("what_now", {"chat_line": None}), role=role)
    offered = {t["function"]["name"] for t in seen[0]["tools"]}
    assert not offered & absent and "what_now" in offered


@pytest.mark.parametrize("body", [
    {"choices": [{"message": {"role": "assistant", "content": "Take Pan now."}}]},
    call("what_now", {"chat_line": None}, {"tool_calls": []}),
    call("no_such_tool", {}),
    call("adherence_summary", {"chat_line": None}),
    call("stop_medicine", {"medicine_id": "m-unknown", "chat_line": None}),
    call("log_dose", {"slot": "morning", "taken": True, "medicine_ids": ["m-unknown"], "chat_line": None}),
    call("log_dose", {"slot": "dawn", "taken": True, "medicine_ids": None, "chat_line": None}),
    call("set_slot_time", {"slot": "night", "time": "25:99", "chat_line": None}),
    call("what_now", {"chat_line": None, "extra": 1}),
    call("what_now", {"chat_line": 7}),
])
def test_bad_replies_fall_back_to_the_rules_router(body):
    result, _ = choose(body, text="abhi kaun si dawai")
    assert result["tool"] == rules.route("abhi kaun si dawai", "en", "patient", MEDS)["tool"] == "what_now"
    assert result["chat_line"] is None


def test_malformed_argument_json_falls_back():
    body = call("what_now", {})
    body["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = "{not json"
    result, _ = choose(body, text="abhi kaun si dawai")
    assert result["tool"] == "what_now" and result["chat_line"] is None


@pytest.mark.parametrize("kwargs", [{"raises": httpx.ConnectError("down")}, {"status": 429, "body": {"error": {}}}])
def test_provider_errors_fall_back(kwargs):
    kwargs.setdefault("body", None)
    result, _ = choose(**kwargs, text="abhi kaun si dawai")
    assert result["tool"] == "what_now"


def test_text_content_next_to_a_tool_call_is_discarded():
    result, _ = choose(call("help", {"chat_line": None}, {"content": "Take Pan 40 now"}))
    assert result == {"tool": "help", "args": {}, "chat_line": None}


def test_stop_medicine_uses_the_name_matched_on_the_server():
    result, _ = choose(call("stop_medicine", {"medicine_id": "m-dolo-2", "chat_line": None}), text="Pan band karo")
    assert result["tool"] == "stop_medicine" and result["args"] == {"medicine_id": "m-pan-1"}


def test_stop_medicine_without_a_spoken_name_is_not_understood():
    result, _ = choose(call("stop_medicine", {"medicine_id": "m-dolo-2", "chat_line": None}), text="stop it now")
    assert result["tool"] == "not_understood" and result["args"] == {}


def test_set_slot_time_is_mapped():
    result, _ = choose(call("set_slot_time", {"slot": "night", "time": "21:30", "chat_line": None}))
    assert result["args"] == {"slot": "night", "time": "21:30"}


def test_turn_uses_the_llm_router_and_filters_its_chat_line(tmp_path):
    from tests.turn_support import Rig, pill

    rig = Rig(tmp_path, openrouter_api_key="k")
    rig.seed(pill("Pan"))
    rig.clock.at(8, 10)
    rig.ctx.llm_client, _ = client_for(call("what_now", {"chat_line": "Take Pan 40 now"}))
    result = rig.turn("hmm what do I take")
    assert rig.ids(result) == ["what_now.due"] and result["debug"]["router"] == "llm"
    assert all(line["kind"] == "fact" for line in result["lines"])
    rig.ctx.llm_client, _ = client_for(call("what_now", {"chat_line": "Good, keep going"}))
    last = rig.turn("hmm what do I take")["lines"][-1]
    assert (last["kind"], last["text"]) == ("chat", "Good, keep going")


def test_llm_invented_slot_time_is_not_applied(tmp_path):
    from tests.turn_support import Rig

    rig = Rig(tmp_path, openrouter_api_key="k")
    before = rig.store.get_patient(rig.pid)["slot_times"]
    rig.ctx.llm_client, _ = client_for(call("set_slot_time", {"slot": "night", "time": "22:00", "chat_line": None}))
    assert rig.ids(rig.turn("change my night time")) == ["not_understood"]
    assert rig.store.get_patient(rig.pid)["slot_times"] == before
    assert rig.ids(rig.turn("raat ka time badlo 9 baje")) == ["not_understood"]
    rig.ctx.llm_client, _ = client_for(call("set_slot_time", {"slot": "night", "time": "21:00", "chat_line": None}))
    assert rig.ids(rig.turn("raat ka time badlo 9 baje")) == ["slot.confirm_prompt"]
    assert rig.ids(rig.turn("haan")) == ["slot.time_changed"]


def test_notify_tool_has_a_strict_required_kind_enum():
    client, seen = client_for(call("notify_guardian", {"kind": "need_help", "chat_line": None}))
    llm_agent.choose_tool(settings(), LONG, "patient", MEDS, "en", client=client)
    tool = next(t for t in seen[0]["tools"] if t["function"]["name"] == "notify_guardian")["function"]
    assert tool["strict"] and "kind" in tool["parameters"]["required"]
    assert tool["parameters"]["properties"]["kind"]["enum"] == ["doing_well", "medicine_out", "unwell", "need_help"]


@pytest.mark.parametrize("said,model_kind,final", [
    ("I am fine, bukhar hai, tell my family", "doing_well", "unwell"),
    ("please tell my family something", "need_help", "need_help"),
])
def test_urgent_words_in_the_transcript_beat_the_models_kind(said, model_kind, final):
    result, _ = choose(call("notify_guardian", {"kind": model_kind, "chat_line": "Sure, done"}), text=said)
    assert result == {"tool": "notify_guardian", "args": {"kind": final}, "chat_line": None}


@pytest.mark.parametrize("model,said,role,final", [
    (call("what_now", {"chat_line": "Sure"}), "I feel dizzy, which medicine now", "patient",
     {"tool": "notify_guardian", "args": {"kind": "unwell"}, "chat_line": None}),
    (call("what_now", {"chat_line": None}), "I feel dizzy, which medicine now", "guardian",
     {"tool": "what_now", "args": {}, "chat_line": None}),
    (call("notify_guardian", {"kind": "doing_well", "chat_line": None}), "tell my family something", "patient",
     {"tool": "notify_guardian", "args": {}, "chat_line": None}),
])
def test_urgent_words_override_the_models_tool_and_doing_well_needs_well_words(model, said, role, final):
    result, _ = choose(model, text=said, role=role)
    assert result == final


def test_urgent_patient_words_skip_the_model_but_a_guardian_still_calls_it():
    client, seen = client_for(call("what_now", {"chat_line": None}))
    said = "I feel dizzy today so tell me which medicine is due now"
    result = llm_agent.choose_tool(settings(), said, "patient", MEDS, "en", client=client)
    assert result == {"tool": "notify_guardian", "args": {"kind": "unwell"}, "chat_line": None}
    assert seen == []
    llm_agent.choose_tool(settings(), said, "guardian", MEDS, "en", client=client)
    assert len(seen) == 1


@pytest.mark.parametrize("text,lang", [
    ("my chest hurts, can I take it with milk", "en"),
    ("मेरे सीने में दर्द है, क्या दूध के साथ ले सकता हूँ", "hi"),
    ("mere seene mein dard hai, kya doodh ke saath le sakta hoon", "hi"),
    ("माझ्या छातीत दुखतंय, दुधासोबत घेऊ का", "mr"),
    ("আমার বুকে ব্যথা করছে, দুধের সাথে খেতে পারি কি", "bn"),
])
def test_urgent_speech_never_calls_the_model(text, lang):
    def fail(request):
        raise AssertionError("model called")

    client = httpx.Client(transport=httpx.MockTransport(fail))
    result = llm_agent.choose_tool(settings(), text, "patient", MEDS, lang, client=client)
    assert result == {"tool": "notify_guardian", "args": {"kind": "unwell"}, "chat_line": None}


def test_request_turns_reasoning_off_and_bounds_output():
    _, seen = choose(call("what_now", {"chat_line": None}))
    assert seen[0]["reasoning"] == {"enabled": False}
    assert seen[0]["max_tokens"] == 400


def test_slow_model_times_out_to_the_rules_answer():
    result, _ = choose(None, text="abhi kaun si dawai", raises=httpx.ReadTimeout("slow"))
    assert result["tool"] == "what_now" and result["chat_line"] is None


@pytest.mark.parametrize("text,lang,role,tool,calls", [
    ("which medicine now", "en", "patient", "what_now", 0),
    ("अभी कौन सी दवाई", "hi", "patient", "what_now", 0),
    ("stock add karna hai", "hi", "patient", "start_add_stock", 0),
    ("adherence summary", "en", "guardian", "adherence_summary", 0),
    ("I took it", "en", "patient", "log_dose", 1),
    ("which medicine now, no wait, show my schedule", "en", "patient", "day_schedule", 1),
    ("मुझे आज की दवाई का पूरा हाल बताओ कृपया जल्दी से अभी", "hi", "patient", "day_schedule", 1),
    ("adherence summary", "en", "patient", "not_allowed", 1),
    ("aaj ki dawai le li", "hi", "patient", "help", 1),
    ("parchi record mat karo", "hi", "patient", "help", 1),
    ("kal subah kaun si dawai", "hi", "patient", "what_now", 1),
])
def test_rules_answer_simple_requests_before_the_model(text, lang, role, tool, calls):
    client, seen = client_for(call(tool, {"chat_line": None, **({"taken": True} if tool == "log_dose" else {})}))
    result = llm_agent.choose_tool(settings(), text, role, MEDS, lang, client=client)
    assert len(seen) == calls
    assert result["tool"] == tool and result["chat_line"] is None
