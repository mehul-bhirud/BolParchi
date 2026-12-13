"""Keyword router for the no key mode, plus yes/no, number and cancel reading."""
import re
import json
import pathlib
import unicodedata

from app import vocab
from app.agent.chatfilter import tokens
from app.vocab import fold

_W = json.loads((pathlib.Path(__file__).with_name("rules_words.json")).read_text(encoding="utf-8"))

# Tools each role may not use; everything else is open to both.
_DENIED = {"patient": {"adherence_summary"}, "guardian": {"log_dose", "notify_guardian"}}
# Order matters: the more specific intents are tried first.
_ORDER = ("stop_medicine", "start_add_stock", "start_prescription", "stock_status", "notify_guardian",
          "adherence_summary", "set_medicine_time", "set_slot_time", "day_schedule", "log_dose", "what_now", "help")


def _phrases(words):
    return [tuple(tokens(w)) for w in words]


_YES = {lang: _phrases(words) for lang, words in _W["yes"].items()}
_NO = {lang: _phrases(words) for lang, words in _W["no"].items()}
# Extra yes phrases, counted only where the app is asking whether to save.
_SAVE = _phrases(_W["save"])
_NEGATIVE = _phrases(_W["wrong"])
_QUESTION = {lang: set(tokens(" ".join(_W["question"] + (_W["question_mr"] if lang == "mr" else []))))
             for lang in _YES}
_QUESTION_LEAD = {fold(w) for w in _W["question_lead"]}
_FILLERS = {fold(w) for w in _W["fillers"]}
_MAX_ANSWER = 6
_CANCEL = _phrases(_W["cancel"])
_INTENTS = {tool: _phrases(words) for tool, words in _W["intents"].items()}
_SLOTS = {slot: _phrases(words) for slot, words in _W["slots"].items()}
_NOT_TAKEN = _phrases(_W["not_taken"])
_TAKE = list(_INTENTS["log_dose"])
_NEGATION = _phrases(_W["negation"])
_NEG_SUFFIX = tuple(_W["negation_suffix"])
_CORRECTION = _phrases(_W["correction"])
_SKIP = _phrases(_W["skip"])
_DAY_SHIFT = _phrases(_W["day_shift"])
_FOLLOW_UP = {fold(w) for w in _W["follow_up"]}
_RULES_ONLY = set(_W["rules_only"]["intents"])
_RULES_ONLY_MAX_TOKENS = _W["rules_only"]["max_tokens"]
_INTENTS["log_dose"] += _NOT_TAKEN
_WELL = _phrases(_W["messages"]["well"])
_KIND_WORDS = {kind: _phrases(words) for kind, words in _W["messages"]["kinds"].items()}
# Patient message kinds; the urgent ones are sent at once and need no "tell my family".
MESSAGE_KINDS = ("doing_well", "medicine_out", "unwell", "need_help")
URGENT_KINDS = ("medicine_out", "unwell", "need_help")
_URGENT_ORDER = ("unwell", "medicine_out", "need_help")
_NUMBER_BY_WORD = {fold(w): float(v) for v, words in vocab.NUMBER_WORDS.items() for w in words}


def _has(toks, phrases):
    for ph in phrases:
        n = len(ph)
        if n and any(tuple(toks[i:i + n]) == ph for i in range(len(toks) - n + 1)):
            return True
    return False


def _spans(toks, phrases):
    """(start, end) of every phrase match in the tokens."""
    return [(i, i + len(ph)) for ph in phrases if ph for i in range(len(toks) - len(ph) + 1)
            if tuple(toks[i:i + len(ph)]) == ph]


def _negations(toks):
    """End positions of negation words, including Bengali verbs ending in the negative suffix."""
    ends = [e for _, e in _spans(toks, _NEGATION)]
    return ends + [i + 1 for i, t in enumerate(toks) if len(t) > len(_NEG_SUFFIX[0]) and t.endswith(_NEG_SUFFIX)]


def has_day_shift(toks):
    """True when the tokens name another day, such as kal or tomorrow."""
    return _has(toks, _DAY_SHIFT)


def has_negation_or_correction(toks):
    """True when the tokens hold a negation or a self-correction word."""
    return bool(_negations(toks)) or _has(toks, _CORRECTION)


def intents_in(toks):
    """Every tool whose phrases appear in the tokens."""
    found = {tool for tool in _ORDER if _has(toks, _INTENTS[tool])}
    return (found | {"set_slot_time"}) if _slot_time_request(toks) else found


def _after_correction(toks):
    """Tokens after the last correction marker."""
    ends = [e for _, e in _spans(toks, _CORRECTION)]
    return toks[max(ends):] if ends else toks


def _taken(toks):
    """True for a plain take, False for a negated one, None when a take phrase follows the negation."""
    cover = _spans(toks, _NOT_TAKEN)
    ends = _negations(toks) + [e for _, e in cover]
    if not ends:
        return True
    late = [s for s, _ in _spans(toks, _TAKE) if s >= max(ends) and not any(a <= s < b for a, b in cover)]
    return None if late else False


def _only_yes(toks, phrases):
    """True when the whole utterance is made of yes phrases, for example 'ji haan'."""
    if not toks:
        return False
    reach = {0}
    for at in range(len(toks)):
        if at in reach:
            reach |= {at + len(ph) for ph in phrases if ph and tuple(toks[at:at + len(ph)]) == ph}
    return len(toks) in reach


def _short_yes(toks, phrases):
    """A yes phrase of one or two words leads the answer and nothing after it denies or asks."""
    return any(ph and len(ph) <= 2 and tuple(toks[:len(ph)]) == ph for ph in phrases)


def yes_no(text, lang, save=False):
    """'yes' only for a short plain answer in the language; questions and mixed answers are 'unclear'.

    With `save`, words such as "save it" also count as yes (for the save confirms only)."""
    lang = lang if lang in _YES else "en"
    raw = text or ""
    toks = [t for t in tokens(raw) if t not in _FILLERS]
    yes_words = _YES[lang] + (_SAVE if save else [])
    yes, no = _has(toks, yes_words), _has(toks, _NO[lang])
    asking = _asking(raw, toks, lang)
    if no and not yes:
        return "no"
    if not yes or no or asking or len(toks) > _MAX_ANSWER or _has(toks, _NEGATIVE):
        return "unclear"
    if _only_yes(toks, yes_words) or _short_yes(toks, yes_words):
        return "yes"
    return "unclear"


def bare_answer(text, lang, save=False):
    """True when the whole utterance is yes or no words, with no correction or request after them."""
    lang = lang if lang in _YES else "en"
    toks = [t for t in tokens(text or "") if t not in _FILLERS]
    return not toks or _only_yes(toks, _YES[lang] + _NO[lang] + (_SAVE if save else []))


def is_cancel(text, lang):
    return _has(tokens(text or ""), _CANCEL)


def is_skip(text, lang):
    return _has(tokens(text or ""), _SKIP)


def allowed(role, tool):
    """False when the role may not use the tool."""
    return tool not in _DENIED.get(role, ())


def parse_number(text, lang):
    """First number in the text, as digits (any script) or a number word; None when absent."""
    for tok in tokens(text or ""):
        if all(unicodedata.category(c) == "Nd" for c in tok):
            return float(int("".join(str(unicodedata.digit(c)) for c in tok)))
        if tok in _NUMBER_BY_WORD:
            return _NUMBER_BY_WORD[tok]
    return None


def urgent_kind(toks):
    """The urgent message kind named in the tokens, else None. Negated well words count as unwell."""
    return next((k for k in _URGENT_ORDER if _has(toks, _KIND_WORDS[k])), None)


def says_well(toks):
    """True when the tokens hold a well phrase such as 'main theek hoon'."""
    return _has(toks, _WELL)


def message_kind(toks, language=None):
    """Patient message kind in the tokens: an urgent one, else doing_well (well and family phrase), else None."""
    urgent = urgent_kind(toks)
    if urgent:
        return urgent
    if says_well(toks) and _has(toks, _INTENTS["notify_guardian"]):
        return "doing_well"
    return None


def slots_in(toks):
    """Every slot named in the tokens, in day order."""
    return [slot for slot, phrases in _SLOTS.items() if _has(toks, phrases)]


def _slot_in(toks):
    for slot, phrases in _SLOTS.items():
        if _has(toks, phrases):
            return slot
    return None


def _name_tokens(row):
    """Folded name tokens (no numbers) of one medicine row, one set per known name."""
    item = row.get("item") or {}
    out = []
    for value in (row.get("brand"), item.get("name_core"), item.get("name_matched"), item.get("name_heard")):
        toks = tuple(t for t in tokens(value or "") if not t.isdigit())
        if toks and toks not in out:
            out.append(toks)
    return out


def _named_medicine(toks, medicines):
    """Id of the one medicine named in the speech; the most specific name wins, else None."""
    found = []
    for row in medicines:
        hits = [n for n in _name_tokens(row) if _has(toks, [n])]
        if hits:
            found.append((row["id"], max(hits, key=len)))
    best = [(i, n) for i, n in found
            if not any(len(m) > len(n) and set(n) < set(m) for _, m in found)]
    return best[0][0] if len(best) == 1 else None


_PM_SLOTS = ("afternoon", "evening", "night")
_TIME_WORDS = {t for w in _W["slot_time_words"] for t in tokens(w)}
_TIME_VERBS = _phrases(_W["slot_time_verbs"])
# Verb stems whose following "do" or "de" is a verb particle, not a clock hour.
_VERB_STEMS = {fold(w) for w in ("kar", "kr", "de", "le", "rakh")}
_HALF = {fold(w) for w in ("saade", "sade", "साढ़े", "साडे", "साढे")}


def _clock_word_after(toks, i):
    """True when the number at `i`, with its minutes, is followed by a clock word such as baje."""
    j = i + 1
    if j < len(toks) and parse_number(toks[j], "en") is not None and parse_number(toks[j], "en") < 60:
        j += 1
    return j < len(toks) and toks[j] in _CLOCK_WORDS


def _clock(toks, slot=None):
    """24 hour 'HH:MM' from speech like '9 baje', '8:30' or '8 pm'; None when no valid time is said."""
    nums = [(i, t) for i, t in enumerate(toks)
            if parse_number(t, "en") is not None and not (i and toks[i - 1] in _VERB_STEMS)]
    # The number said with "baje" wins; one before a dose word ("1 goli", "5 din") is never a time.
    pick = next((k for k, (i, _) in enumerate(nums) if _clock_word_after(toks, i)), None)
    if pick is None:
        pick = next((k for k, (i, _) in enumerate(nums)
                     if not (i + 1 < len(toks) and toks[i + 1] in _NOT_CLOCK)), None)
    if pick is None:
        return None
    at, tok = nums[pick]
    hour = int(parse_number(tok, "en"))
    minute = 0
    if at > 0 and toks[at - 1] in _HALF:
        minute = 30
    elif pick + 1 < len(nums) and nums[pick + 1][0] == at + 1 and parse_number(nums[pick + 1][1], "en") < 60:
        minute = int(parse_number(nums[pick + 1][1], "en"))
    if "pm" in toks or (slot in _PM_SLOTS and "am" not in toks):
        hour += 12 if 1 <= hour <= 11 else 0
    elif "am" in toks and hour == 12:
        hour = 0
    return f"{hour:02d}:{minute:02d}" if 0 <= hour <= 23 else None


_AFTER_THAT = [tuple(tokens(p)) for p in (
    "after that", "after this", "and then", "then what", "next after", "uske baad", "iske baad", "us ke baad",
    "phir", "fir kaun", "उसके बाद", "इसके बाद", "फिर", "त्यानंतर", "नंतर", "তারপর", "এরপর")]


def asks_after_that(toks):
    """True for 'and after that?', asking for the dose that follows the next one."""
    return _has(toks, _AFTER_THAT)


def spoke_am_pm(toks):
    """True when the tokens say am or pm."""
    return "am" in toks or "pm" in toks


def _time_args(toks):
    """Slot and 24 hour time from speech like 'raat ka time 9 baje' or '8:30'; None when unclear."""
    slot = _slot_in(toks)
    at = _clock(toks, slot) if slot else None
    return {"slot": slot, "time": at} if at else None


_MEDICINE_TIME_WORDS = {fold(w) for w in _W["medicine_time_words"]}
_CLOCK_WORDS = _MEDICINE_TIME_WORDS - {"at", "for", "to"}
# Past-tense words: "10 baje li thi" reports a dose taken, it does not set a time.
_PAST = {fold(w) for w in ("li", "liya", "thi", "tha", "took", "taken", "ली", "लिया", "थी", "था", "घेतली", "घेतले",
                           "खाली", "খেয়েছি", "নিয়েছি")}
_NOT_CLOCK = {fold(w) for words in vocab.UNIT_WORDS.values() for w in words} | {
    fold(w) for w in ("गोळी", "गोळ्या", "patti", "पत्ती", "strip", "strips", "din", "दिन", "days", "day", "दिवस", "দিন")}
_CLOCK_IN_TEXT = re.compile(r"(?<![\d.])([01]?\d|2[0-3])[:.][0-5]\d(?![\d.])")
_STRENGTH_UNITS = {fold(w) for w in _W["strength_units"]}


def _without_name_and_strength(toks, row):
    """The tokens minus this medicine's name and the strength number that follows it, so '40' is not a time."""
    spans = [s for n in _name_tokens(row) for s in _spans(toks, [n])]
    if not spans:
        return toks
    start, end = max(spans, key=lambda s: s[1] - s[0])
    kept = toks[:start] + toks[end:]
    item = row.get("item") or {}
    strengths = {t for v in (row.get("brand"), item.get("name_heard"), item.get("name_matched"),
                             item.get("strength")) for t in tokens(v or "") if t.isdigit()}
    if start < len(kept) and parse_number(kept[start], "en") is not None:
        nxt = kept[start + 1] if start + 1 < len(kept) else None
        if kept[start] in strengths or parse_number(kept[start], "en") > 23 or nxt in _STRENGTH_UNITS:
            kept = kept[:start] + kept[start + 1:]
            if nxt in _STRENGTH_UNITS:
                kept = kept[:start] + kept[start + 1:]
    return kept


def medicine_time_args(toks, medicines, raw=None):
    """{medicine_ids, slot, time} for one medicine named with a clock time ('Pan 40 subah 8:30 baje'), else None.

    `slot` is None when no period is said. Questions, dose logs and day shifts are not time changes.
    """
    named = _named_medicine(toks, medicines)
    if named is None or raw is not None and "?" in raw:
        return None
    if _has(toks, _INTENTS["log_dose"]) or has_day_shift(toks) or len(slots_in(toks)) > 1:
        return None
    row = next(m for m in medicines if m["id"] == named)
    rest = _without_name_and_strength(toks, row)
    # A written clock time like "2:10" counts on its own, without "baje" or "at".
    clock_said = raw is not None and _CLOCK_IN_TEXT.search(raw) is not None
    if not (clock_said or set(rest) & _MEDICINE_TIME_WORDS or set(rest) & _TIME_WORDS or _has(rest, _TIME_VERBS)):
        return None
    slot = _slot_in(rest)
    at = _clock(rest, slot)
    return {"medicine_ids": [named], "slot": slot, "time": at} if at else None




def unnamed_time_args(toks, medicines, raw=None):
    """{medicine_ids: [], slot, time} for a dose time said with "baje" but no medicine name heard, else None."""
    if not medicines or _named_medicine(toks, medicines) is not None or raw is not None and "?" in raw:
        return None
    if _has(toks, _INTENTS["log_dose"]) or has_day_shift(toks) or len(slots_in(toks)) > 1 or _slot_time_request(toks):
        return None
    if not (set(toks) & _CLOCK_WORDS or raw is not None and _CLOCK_IN_TEXT.search(raw)) or set(toks) & _PAST:
        return None
    slot = _slot_in(toks)
    at = _clock(toks, slot)
    return {"medicine_ids": [], "slot": slot, "time": at} if at else None


def named_medicine(toks, medicines):
    """Id of the one medicine named in the speech, else None."""
    return _named_medicine(toks, medicines)


def _slot_time_request(toks):
    """Slot plus clock time, with a time word or set verb; dose logs are left to log_dose."""
    if _has(toks, _INTENTS["log_dose"]):
        return False
    if not (any(t in _TIME_WORDS for t in toks) or _has(toks, _TIME_VERBS)):
        return False
    return _time_args(toks) is not None


def _asking(raw, toks, lang):
    """True for a question mark, a question lead word or a question word."""
    lang = lang if lang in _QUESTION else "en"
    return "?" in raw or bool(toks and toks[0] in _QUESTION_LEAD) or any(t in _QUESTION[lang] for t in toks)


def signals(transcript, lang, role, medicines):
    """Strong and weak cues in the speech plus the rules route, as plain JSON data."""
    raw = transcript or ""
    toks = tokens(raw)
    strong = []
    urgent = urgent_kind(toks) if role == "patient" else None
    if urgent:
        strong.append({"type": "urgent", "value": urgent})
    strong += [{"type": "intent", "value": tool} for tool in _ORDER if tool in intents_in(toks)]
    plain = _after_correction(toks)
    if not _asking(raw, toks, lang) and (medicine_time_args(plain, medicines, raw)
                                         or unnamed_time_args(plain, medicines, raw)):
        strong.append({"type": "intent", "value": "set_medicine_time"})
    args = _time_args(toks)
    weak = {
        "medicine_ids": [row["id"] for row in medicines if any(_has(toks, [n]) for n in _name_tokens(row))],
        "slot": _slot_in(toks),
        "time": args["time"] if args else None,
        "negation": bool(_negations(toks)),
        "correction": _has(toks, _CORRECTION),
        "day_shift": has_day_shift(toks),
        "question": _asking(raw, toks, lang),
        "follow_up": bool(toks and toks[0] in _FOLLOW_UP),
        "long": len(toks) > _RULES_ONLY_MAX_TOKENS,
    }
    return {"strong": strong, "weak": weak, "route": route(raw, lang, role, medicines)}


def rules_only(sig):
    """True when the rules alone should answer: urgent, or plain simple requests with no doubt cues."""
    strong, weak = sig["strong"], sig["weak"]
    if any(s["type"] == "urgent" for s in strong):
        return True
    if weak["medicine_ids"] and weak["question"]:
        return False
    intents = {s["value"] for s in strong if s["type"] == "intent"}
    # A medicine time is read back for a yes, so a longer sentence is still safe for the rules.
    long = weak["long"] and intents != {"set_medicine_time"}
    return bool(intents) and intents <= _RULES_ONLY and sig["route"]["tool"] in _RULES_ONLY \
        and not (weak["negation"] or weak["correction"] or weak["day_shift"] or long)


def route(transcript, lang, role, medicines):
    """Map speech to {"tool", "args"}; a tool the role may not use gives not_allowed."""
    toks = tokens(transcript or "")
    kind = message_kind(toks, lang) if role == "patient" else None
    if kind:
        return {"tool": "notify_guardian", "args": {"kind": kind}}
    toks = _after_correction(toks)
    med_time = None if _asking(transcript or "", toks, lang) else (
        medicine_time_args(toks, medicines, transcript or "") or unnamed_time_args(toks, medicines, transcript or ""))
    for tool in _ORDER:
        if not _has(toks, _INTENTS[tool]) and not (tool == "set_slot_time" and _slot_time_request(toks)) \
                and not (tool == "set_medicine_time" and med_time):
            continue
        if tool in _DENIED.get(role, ()):
            return {"tool": "not_allowed", "args": {}}
        if tool == "stop_medicine":
            mid = _named_medicine(toks, medicines)
            return {"tool": tool, "args": {"medicine_id": mid}} if mid is not None \
                else {"tool": "not_understood", "args": {}}
        if tool == "set_medicine_time":
            return {"tool": tool, "args": med_time}
        if tool == "set_slot_time":
            args = _time_args(toks)
            return {"tool": tool, "args": args} if args else {"tool": "not_understood", "args": {}}
        if tool == "log_dose":
            taken = _taken(toks)
            if taken is None:
                return {"tool": "not_understood", "args": {}}
            args = {"taken": taken}
            slot = _slot_in(toks)
            if slot:
                args["slot"] = slot
            return {"tool": tool, "args": args}
        return {"tool": tool, "args": {}}
    return {"tool": "not_understood", "args": {}}
