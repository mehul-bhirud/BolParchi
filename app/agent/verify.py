"""Checks a model answer against the database and the caller's words, then renders only fixed or stored text."""
from app.agent import chatfilter, facts as fact_store, replies, rules

MAX_FACTS = 3
# Tools whose reply never opens a question, so a friendly line may follow the facts.
_READ_ONLY = {"what_now", "day_schedule", "stock_status", "adherence_summary", "help"}
_NO_ARGS = ("medicine_ids", "slot", "time", "taken", "kind")


def _named(toks, medicines):
    return [m["id"] for m in medicines if any(rules._has(toks, [n]) for n in rules._name_tokens(m))]


def _from_memory(memory, medicines):
    """Medicine ids named in the newest recalled exchange that names any."""
    for turn in reversed(list((memory or {}).get("turns") or [])):
        found = _named(chatfilter.tokens(f"{turn['transcript']} {turn['reply']}"), medicines)
        if found:
            return found
    return []


def _action(raw, toks, medicines, role, named):
    """The action with every critical field taken from the caller's words, or None."""
    if not isinstance(raw, dict) or raw.get("tool") not in _READ_ONLY | set(rules._ORDER) | {"not_understood", "not_allowed"}:
        return None
    tool = raw["tool"]
    out = {"tool": tool, **{k: None for k in _NO_ARGS}, "medicine_ids": []}
    heard = rules._after_correction(toks)
    if tool == "stop_medicine":
        one = rules._named_medicine(toks, medicines)
        return {**out, "medicine_ids": [one]} if one else {**out, "tool": "not_understood"}
    if tool == "set_medicine_time":
        args = rules.medicine_time_args(heard, medicines, "")
        return {**out, **args} if args else {**out, "tool": "not_understood"}
    if tool == "set_slot_time":
        args = rules._time_args(heard)
        return {**out, **args} if args else {**out, "tool": "not_understood"}
    if tool == "log_dose":
        taken = rules._taken(heard)
        if taken is None:
            return {**out, "tool": "not_understood"}
        slot = rules._slot_in(heard)
        ids = [i for i in raw.get("medicine_ids") or [] if i in named]
        return {**out, "taken": taken, "slot": slot, "medicine_ids": ids}
    if tool == "day_schedule":
        return {**out, "slot": rules._slot_in(heard)}
    if tool == "notify_guardian":
        return {**out, "kind": rules.message_kind(toks) if role == "patient" else None}
    return out


def verify(result, medicines, facts, transcript, lang, role="patient", memory=None, signals=None, drugs=()):
    """Return the checked answer: action, medicine_refs, fact_ids, free_text, ask_doctor, offer_family. Nothing unverified survives."""
    toks = chatfilter.tokens(transcript or "")
    urgent = rules.urgent_kind(toks) if role == "patient" else None
    base = {"action": None, "medicine_refs": [], "fact_ids": [], "free_text": None, "ask_doctor": False, "offer_family": False}
    if urgent:
        action = {"tool": "notify_guardian", **{k: None for k in _NO_ARGS}, "medicine_ids": [], "kind": urgent}
        return {**base, "action": action}
    known = {m["id"] for m in medicines}
    named = _named(toks, medicines)
    sig = signals or rules.signals(transcript or "", lang, role, medicines)
    if not named and sig["weak"]["follow_up"]:
        named = _from_memory(memory, medicines)
    refs = [i for i in dict.fromkeys(result.get("medicine_refs") or []) if i in known and i in named]
    action = _action(result.get("action"), toks, medicines, role, named)
    scope = refs + [i for i in (action or {}).get("medicine_ids", []) if i not in refs]
    chosen = []
    for fid in result.get("fact_ids") or []:
        owner = next((m for m in scope if fid in (facts or {}).get(m, ())), None)
        if owner and fid not in chosen and fact_store.text(fid, lang):
            chosen.append(fid)
    chosen = chosen[:MAX_FACTS]
    out = {**base, "action": action, "fact_ids": chosen, "medicine_refs": refs}
    if chosen:
        tool = (action or {}).get("tool")
        names = chatfilter.names_for([m["item"] for m in medicines], drugs)
        if not result.get("clinical") and (tool is None or tool in _READ_ONLY):
            out["free_text"] = chatfilter.accept(result.get("free_text"), names, lang)
    elif result.get("clinical"):
        out["ask_doctor"] = True
        out["offer_family"] = role == "patient"
    return out


def render(verified, lang, quiet=False):
    """Lines as (kind, text): stored or fixed text is 'fact', filtered free text is 'chat'; quiet drops the chat."""
    lines = [("fact", fact_store.text(fid, lang)) for fid in verified["fact_ids"]]
    if verified["ask_doctor"]:
        lines += [("fact", t) for t in replies.build("answer.ask_doctor", lang)]
    if verified["offer_family"]:
        lines += [("fact", t) for t in replies.build("answer.offer_family", lang)]
    if verified["free_text"] and not quiet and verified["fact_ids"]:
        lines.append(("chat", verified["free_text"]))
    return lines
