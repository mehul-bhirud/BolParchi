"""Picks one tool for a transcript with OpenRouter tool calling; any doubt falls back to the rules router."""
import json
import logging
import re

import httpx

from app import openrouter
from app.agent import rules
from app.domain.schedule import SLOTS

log = logging.getLogger(__name__)

# Fail over to the rules router when the model has not replied in about 4 s.
AGENT_TIMEOUT = httpx.Timeout(4.0, connect=2.0)
MAX_TOKENS = 400
# Plain requests the rules answer without a model call: short, no negation or day-shift word, no other intent.
_RULES_FIRST = {"start_prescription", "start_add_stock", "stock_status", "day_schedule", "help",
                "adherence_summary", "what_now"}
_RULES_FIRST_MAX_TOKENS = 8

_CHAT = {"type": ["string", "null"], "description": "Optional short friendly sentence with no numbers and no medicine names."}
_SLOT = {"type": "string", "enum": list(SLOTS)}
_TIME = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")

# name -> (description, properties). Every property is required; optional ones accept null.
_TOOLS = {
    "what_now": ("Which medicines are due now, else the next ones.", {}),
    "day_schedule": ("Today's medicines by time of day.", {}),
    "log_dose": ("The user says they took, or did not take, a dose.", {
        "slot": {"type": ["string", "null"], "enum": [*SLOTS, None]},
        "medicine_ids": {"type": ["array", "null"], "items": {"type": "string"}},
        "taken": {"type": "boolean"}}),
    "start_prescription": ("Start recording a new prescription.", {}),
    "start_add_stock": ("Start adding stock from a photo of a medicine pack.", {}),
    "stock_status": ("How many days of medicine are left.", {}),
    "adherence_summary": ("Taken, missed and unconfirmed doses over the last days.", {}),
    "notify_guardian": (
        "The patient wants their family told something. kind: doing_well when they say they are fine; "
        "medicine_out when their medicine ran out; unwell when they feel sick, dizzy, in pain or not well; "
        "need_help when they ask for help. If they sound unwell, never use doing_well.",
        {"kind": {"type": "string", "enum": list(rules.MESSAGE_KINDS)}}),
    "set_slot_time": ("Change the clock time of a time of day.", {
        "slot": _SLOT, "time": {"type": "string", "description": "24 hour HH:MM"}}),
    "stop_medicine": ("Stop one medicine.", {"medicine_id": {"type": "string"}}),
    "help": ("What the assistant can do.", {}),
    "not_understood": ("The request fits no other tool.", {}),
}

_SYSTEM = (
    "You route a spoken request about medicines. Always call exactly one tool and never answer in text. "
    "chat_line is only a short friendly acknowledgement, written in the language whose code is {language}; "
    "it never states what was done, said, sent or found, and never holds a medicine name, a number, a dose or a time. "
    "Caller role: {role}. Spoken language code: {language}. Medicine ids on file: {ids}.")


def _tool_defs(role):
    out = []
    for name, (description, props) in _TOOLS.items():
        if not rules.allowed(role, name):
            continue
        properties = {**props, "chat_line": _CHAT}
        out.append({"type": "function", "function": {
            "name": name, "description": description, "strict": True,
            "parameters": {"type": "object", "properties": properties,
                           "required": list(properties), "additionalProperties": False}}})
    return out


def _fits(value, spec):
    kinds = spec["type"] if isinstance(spec["type"], list) else [spec["type"]]
    names = {str: "string", bool: "boolean", list: "array", type(None): "null"}
    kind = names.get(type(value))
    if kind not in kinds:
        return False
    if "enum" in spec and value not in spec["enum"]:
        return False
    if kind == "array":
        return all(isinstance(v, str) for v in value)
    return True


def _args_ok(tool, args, ids):
    props = {**_TOOLS[tool][1], "chat_line": _CHAT}
    if not isinstance(args, dict) or set(args) != set(props):
        return False
    if not all(_fits(args[k], spec) for k, spec in props.items()):
        return False
    if tool == "set_slot_time" and not _TIME.match(args["time"]):
        return False
    if tool == "stop_medicine" and args["medicine_id"] not in ids:
        return False
    return not (args.get("medicine_ids") and not set(args["medicine_ids"]) <= ids)


def _fallback(transcript, language, role, medicines):
    choice = rules.route(transcript, language, role, medicines)
    return {"tool": choice["tool"], "args": choice.get("args") or {}, "chat_line": None}


def _parse(message, role, ids):
    """The one valid tool call in the reply as {tool, args, chat_line}, else None. Text content is ignored."""
    calls = message.get("tool_calls")
    if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
        return None
    function = calls[0].get("function") or {}
    tool = function.get("name")
    if tool not in _TOOLS or not rules.allowed(role, tool):
        return None
    try:
        args = json.loads(function.get("arguments") or "")
    except (TypeError, ValueError):
        return None
    if not _args_ok(tool, args, ids):
        return None
    chat = args.pop("chat_line")
    if tool == "notify_guardian":
        chat = None
    return {"tool": tool, "args": {k: v for k, v in args.items() if v is not None}, "chat_line": chat}


def choose_tool(settings, transcript, role, medicines, language, client=None) -> dict:
    """Return {"tool", "args", "chat_line"}. `medicines` are active medicine rows; only their ids are sent."""
    if role == "patient":
        urgent = rules.urgent_kind(rules.tokens(transcript))
        if urgent:
            return {"tool": "notify_guardian", "args": {"kind": urgent}, "chat_line": None}
    toks = rules.tokens(transcript)
    if len(toks) <= _RULES_FIRST_MAX_TOKENS and not rules.has_negation_or_correction(toks) \
            and not rules.has_day_shift(toks) \
            and rules.intents_in(toks) <= _RULES_FIRST:
        quick = rules.route(transcript, language, role, medicines)
        if quick["tool"] in _RULES_FIRST:
            return {"tool": quick["tool"], "args": quick.get("args") or {}, "chat_line": None}
    ids = {m["id"] for m in medicines}
    payload = {
        "model": settings.agent_model,
        "messages": [
            {"role": "system", "content": _SYSTEM.format(role=role, language=language,
                                                         ids=", ".join(sorted(ids)) or "none")},
            {"role": "user", "content": transcript}],
        "tools": _tool_defs(role),
        "tool_choice": "auto",
        "provider": {"require_parameters": True},
        "reasoning": {"enabled": False},
        "max_tokens": MAX_TOKENS,
    }
    try:
        message = openrouter.chat(settings.openrouter_api_key, settings.openrouter_base_url, payload,
                                  client=client, timeout=AGENT_TIMEOUT)
    except openrouter.OpenRouterError as e:
        log.warning("agent model call failed: %s", e)
        return _fallback(transcript, language, role, medicines)
    choice = _parse(message, role, ids)
    if choice is None:
        log.warning("agent reply had no usable tool call")
        return _fallback(transcript, language, role, medicines)
    return _grounded(choice, transcript, medicines, role)


def _grounded(choice, transcript, medicines, role):
    """Keep only what the rules find in the transcript; urgent words from a patient always send that urgent kind."""
    toks = rules.tokens(transcript)
    urgent = rules.urgent_kind(toks) if role == "patient" else None
    if urgent:
        return {"tool": "notify_guardian", "args": {"kind": urgent}, "chat_line": None}
    if choice["tool"] == "notify_guardian":
        if choice["args"].get("kind") == "doing_well" and not rules.says_well(toks):
            del choice["args"]["kind"]
    elif choice["tool"] == "stop_medicine":
        named = rules._named_medicine(toks, medicines)
        if named is None:
            return {"tool": "not_understood", "args": {}, "chat_line": choice["chat_line"]}
        choice["args"]["medicine_id"] = named
    elif choice["tool"] == "log_dose" and "medicine_ids" in choice["args"]:
        said = [m["id"] for m in medicines if any(rules._has(toks, [n]) for n in rules._name_tokens(m))]
        kept = [i for i in choice["args"]["medicine_ids"] if i in said]
        if kept:
            choice["args"]["medicine_ids"] = kept
        else:
            del choice["args"]["medicine_ids"]
    return choice
