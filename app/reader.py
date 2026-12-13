"""Rule-based reader: dictated text -> medicine items (docs/architecture/reader-spec.md).

Pure module: no I/O, no network. It never fills a value that was not said.
"""

import re
import unicodedata

from app import vocab
from app.vocab import fold

MAX_ITEMS = 12
MAX_DAYS = 365
SLOT_KEYS = ("morning", "afternoon", "evening", "night")

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_EDGE_PUNCT = " \t,:\"'()[]{}<>“”‘’"
_DOSE_PATTERN = re.compile(r"^\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?){2,3}$")
_DIGITS = re.compile(r"^\d+(?:\.\d+)?$")
_DIGITS_WITH_SUFFIX = re.compile(r"^(\d+(?:\.\d+)?)([a-z]+)$")

_NUMBERS = vocab.number_lookup()
_FORMS = vocab.word_lookup(vocab.FORM_WORDS)
_UNITS = vocab.word_lookup(vocab.UNIT_WORDS)
_DURATION_UNITS = vocab.word_lookup(vocab.DURATION_UNITS)
_STRENGTH_UNITS = {fold(w) for w in vocab.STRENGTH_UNITS}
_FILLERS = {fold(w) for w in vocab.FILLER_WORDS}
_LEADING = {fold(w) for w in vocab.LEADING_WORDS}


def _phrases(table: dict) -> list:
    """(folded phrase tuple, value) pairs, longest first."""
    pairs = [(vocab.phrase(p), value) for value, words in table.items() for p in words]
    return sorted(pairs, key=lambda pair: -len(pair[0]))


def _flat(words: list, value=True) -> list:
    return _phrases({value: words})


_SPECIAL = _flat(vocab.SPECIAL_PHRASES)
_LIMITS = _flat(vocab.LIMIT_PHRASES)
_REASONS = _phrases(vocab.REASON_PHRASES)
_AS_NEEDED = _flat(vocab.AS_NEEDED_PHRASES)
_FOOD = _phrases(vocab.FOOD_PHRASES)
_FREQUENCY = _phrases(vocab.FREQUENCY_PHRASES)
_SLOTS = _phrases(vocab.SLOT_PHRASES)
_CONTINUE_ALWAYS = _flat(vocab.CONTINUE_ALWAYS)
_CONTINUE_IF_NO_DURATION = _flat(vocab.CONTINUE_IF_NO_DURATION)
_JOINING = [p for p, _ in _flat(vocab.JOINING_PHRASES)]

# Every token that can start a schedule phrase ends the medicine name.
_NAME_STOPPERS = {
    p[0]
    for table in (_SPECIAL, _LIMITS, _REASONS, _AS_NEEDED, _FOOD, _FREQUENCY, _SLOTS,
                  _CONTINUE_ALWAYS, _CONTINUE_IF_NO_DURATION)
    for p, _ in table
    if p[0] != vocab.N
}


class _Token:
    __slots__ = ("text", "key", "used")

    def __init__(self, text: str):
        self.text = text
        self.key = fold(text)
        self.used = False


def new_item(n: int, source_text: str) -> dict:
    return {
        "n": n, "name_heard": "", "name_core": "", "name_matched": None, "generic": None,
        "match_status": None, "match_options": [], "strength": None, "form": None,
        "amount": None, "unit": None, "unit_source": None,
        "slots": {k: False for k in SLOT_KEYS}, "bedtime": False, "food": None,
        "duration_days": None, "continue": False, "as_needed": False,
        "as_needed_reason": None, "max_per_day": None, "special": False,
        "source_text": source_text, "flags": [], "not_said": [],
    }


# ---------------------------------------------------------------- text handling

def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(_DEVANAGARI_DIGITS)
    text = re.sub(r"[ \t]+", " ", text).strip()
    text = re.sub(r"(?<=\d)-(?=\d)", "\u0001", text)   # keep dose patterns such as 1-0-1
    text = text.replace("-", " ").replace("\u0001", "-")
    return text


def _segments(text: str) -> list:
    protected = re.sub(r"(?<=\d)\.(?=\d)", "\u0002", text)   # a decimal point is not an end
    parts = re.split(r"[.।॥;?!\n]+", protected)
    return [p.replace("\u0002", ".").strip() for p in parts if p.strip()]


def _tokenise(segment: str) -> list:
    tokens = []
    for raw in segment.replace(",", " ").split():
        word = raw.strip(_EDGE_PUNCT)
        if not word:
            continue
        match = _DIGITS_WITH_SUFFIX.match(word.lower())
        if match and match.group(2) in (_STRENGTH_UNITS | set(_UNITS)):
            tokens.append(_Token(word[:len(match.group(1))]))
            tokens.append(_Token(word[len(match.group(1)):]))
        else:
            tokens.append(_Token(word))
    return tokens


def _can_start_name(token: "_Token") -> bool:
    key = token.key
    return not (_number(token) is not None or _DOSE_PATTERN.match(key) or key in _FORMS
                or key in _UNITS or key in _NAME_STOPPERS)


def _is_medicine_piece(piece: str) -> bool:
    """True when the piece reads as a medicine with a schedule field or strength."""
    tokens = _strip_leading(_tokenise(piece))
    if not tokens:
        return False
    if not _can_start_name(tokens[0]):
        return False
    return _read_segment(tokens, 1, piece) is not None


def _split_on_commas(segment: str) -> list:
    """Split at a comma only when both sides are medicines on their own."""
    pieces = segment.split(",")
    groups = [pieces[0]]
    for piece in pieces[1:]:
        if _is_medicine_piece(groups[-1]) and _is_medicine_piece(piece):
            groups.append(piece)
        else:
            groups[-1] += "," + piece
    return groups


def _strip_leading(tokens: list) -> list:
    """Drop filler words from the front while a real name word follows them."""
    start = 0
    while start < len(tokens) - 1 and tokens[start].key in _LEADING and _can_start_name(tokens[start + 1]):
        start += 1
    return tokens[start:]


def _split_on_joining(tokens: list) -> list:
    groups, current, i = [], [], 0
    while i < len(tokens):
        hit = next((p for p in _JOINING
                    if tuple(t.key for t in tokens[i:i + len(p)]) == p), None)
        if hit:
            if current:
                groups.append(current)
            current, i = [], i + len(hit)
            continue
        current.append(tokens[i])
        i += 1
    if current:
        groups.append(current)
    return groups


# ---------------------------------------------------------------- matching helpers

def _number(token: "_Token"):
    if _DIGITS.match(token.key):
        return float(token.key)
    return _NUMBERS.get(token.key)


def _match_at(tokens: list, i: int, pattern: tuple):
    """Return the numbers captured by <N> if `pattern` matches unused tokens at i, else None."""
    if i + len(pattern) > len(tokens):
        return None
    captured = []
    for offset, part in enumerate(pattern):
        token = tokens[i + offset]
        if token.used:
            return None
        if part == vocab.N:
            value = _number(token)
            if value is None:
                return None
            captured.append(value)
        elif token.key != part:
            return None
    return captured


def _scan(tokens: list, table: list) -> list:
    """Consume every occurrence of any phrase in `table`.

    Returns (value, captured, tokens) hits."""
    hits = []
    i = 0
    while i < len(tokens):
        for pattern, value in table:
            captured = _match_at(tokens, i, pattern)
            if captured is not None:
                matched = tokens[i:i + len(pattern)]
                for t in matched:
                    t.used = True
                hits.append((value, captured, matched))
                i += len(pattern) - 1
                break
        i += 1
    return hits


# ---------------------------------------------------------------- field rules

def _read_name(tokens: list, item: dict) -> None:
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if i > 0 and (_number(t) is not None or _DOSE_PATTERN.match(t.key)
                      or t.key in _FORMS or t.key in _UNITS or t.key in _NAME_STOPPERS):
            break
        i += 1
    name = tokens[:i]
    for t in name:
        t.used = True
    heard = [t.text for t in name]
    item["name_core"] = " ".join(heard)

    if i < len(tokens) and tokens[i].key in _FORMS:
        item["form"] = _FORMS[tokens[i].key]
        tokens[i].used = True
        heard.append(tokens[i].text)
        i += 1

    if i < len(tokens) and _DIGITS.match(tokens[i].key):
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        if nxt is None or nxt.key not in _UNITS:
            strength = [tokens[i]]
            if nxt is not None and nxt.key in _STRENGTH_UNITS:
                strength.append(nxt)
            for t in strength:
                t.used = True
            item["strength"] = " ".join(t.text for t in strength)
            heard.extend(t.text for t in strength)

    item["name_heard"] = " ".join(heard)


def _read_amounts(tokens: list, item: dict) -> bool:
    """Read "<number> <unit>". Returns True when two different amounts were said."""
    said = []
    for i in range(len(tokens) - 1):
        a, b = tokens[i], tokens[i + 1]
        if a.used or b.used or b.key not in _UNITS:
            continue
        value = _number(a)
        if value is None:
            continue
        a.used = b.used = True
        said.append((value, _UNITS[b.key], a, b))
    if len({(v, u) for v, u, _, _ in said}) > 1:
        for _, _, a, b in said:   # show every conflicting amount to the speaker
            a.used = b.used = False
        return True
    if said:
        item["amount"], item["unit"] = said[0][0], said[0][1]
        item["unit_source"] = "said"
    return False


def _read_durations(tokens: list, item: dict) -> bool:
    """Read "<number> <day|week|month>". Out-of-range values stay unused.

    Returns True when two different durations were said; the field is then left empty."""
    days_said = []
    for i in range(len(tokens) - 1):
        a, b = tokens[i], tokens[i + 1]
        if a.used or b.used or b.key not in _DURATION_UNITS:
            continue
        value = _number(a)
        if value is None:
            continue
        days = value * _DURATION_UNITS[b.key]
        if days != int(days) or not 1 <= days <= MAX_DAYS:
            continue   # part days or out of range: left unused for the speaker
        days = int(days)
        days_said.append((days, a, b))
    distinct = {d for d, _, _ in days_said}
    if len(distinct) == 1:
        for _, a, b in days_said:
            a.used = b.used = True
        item["duration_days"] = days_said[0][0]
    elif len(distinct) > 1:
        return True   # every duration phrase stays unused, so the speaker sees them all
    return False


def _read_segment(tokens: list, n: int, source_text: str):
    item = new_item(n, source_text)
    _read_name(tokens, item)
    rest = [t for t in tokens if not t.used]

    if _scan(rest, _SPECIAL):
        item["special"] = True

    for _, captured, _ in _scan(rest, _LIMITS):
        item["max_per_day"] = int(captured[0])
        item["as_needed"] = True
    for reason, _, _ in _scan(rest, _REASONS):
        item["as_needed"] = True
        item["as_needed_reason"] = reason
    if _scan(rest, _AS_NEEDED):
        item["as_needed"] = True

    food_hits = _scan(rest, _FOOD)
    if len({value for value, _, _ in food_hits}) == 1:
        item["food"] = food_hits[0][0]
    else:
        # Conflicting food words: guess nothing and show them all to the speaker.
        for _, _, matched in food_hits:
            for t in matched:
                t.used = False

    pattern_slots, pattern_amounts = set(), []
    for t in rest:
        if not t.used and _DOSE_PATTERN.match(t.key):
            t.used = True
            values = [float(v) for v in t.key.split("-")]
            keys = SLOT_KEYS if len(values) == 4 else ("morning", "afternoon", "night")
            pattern_slots |= {k for k, v in zip(keys, values) if v > 0}
            pattern_amounts += [v for v in values if v > 0]

    # Multi-word time phrases ("subah shaam", "sone se pehle") go before frequency phrases.
    explicit_slots = set()
    for slots, _, _ in _scan(rest, [p for p in _SLOTS if len(p[0]) > 1]):
        explicit_slots |= set(slots)
    frequency_slots = set()
    frequency_said = False
    for slots, _, _ in _scan(rest, _FREQUENCY):
        frequency_slots |= set(slots)
        frequency_said = True

    amount_conflict = _read_amounts(rest, item)
    duration_conflict = _read_durations(rest, item)

    if _scan(rest, _CONTINUE_ALWAYS):
        item["continue"] = True
    continue_if_no_duration = bool(_scan(rest, _CONTINUE_IF_NO_DURATION))

    for slots, _, _ in _scan(rest, _SLOTS):
        explicit_slots |= set(slots)

    if continue_if_no_duration and item["duration_days"] is None and not duration_conflict:
        item["continue"] = True

    # Resolve times of day.
    item["bedtime"] = "bedtime" in explicit_slots
    explicit_slots.discard("bedtime")
    timing_conflict = bool(pattern_slots and explicit_slots and pattern_slots != explicit_slots)
    if timing_conflict:
        chosen = set()
    elif explicit_slots:
        chosen = explicit_slots
    elif pattern_slots:
        chosen = pattern_slots
    else:
        chosen = frequency_slots
    for k in SLOT_KEYS:
        item["slots"][k] = k in chosen

    if amount_conflict or pattern_amounts:
        if amount_conflict or len(set(pattern_amounts)) > 1:
            item["special"] = True
            item["amount"] = None
            item["unit"] = None
            item["unit_source"] = None
        elif item["amount"] is None:
            item["amount"] = pattern_amounts[0]

    if item["form"] is None and item["unit"] in vocab.UNIT_TO_FORM:
        item["form"] = vocab.UNIT_TO_FORM[item["unit"]]

    has_schedule = (item["amount"] is not None or any(item["slots"].values())
                    or item["food"] or item["duration_days"] is not None or item["continue"]
                    or item["as_needed"] or item["special"] or pattern_slots
                    or frequency_said or timing_conflict)
    if not has_schedule and item["strength"] is None:
        for t in tokens:
            t.used = False
        return None

    _raise_flags(item, timing_conflict)
    return item


def _raise_flags(item: dict, timing_conflict: bool) -> None:
    flags = []
    if item["special"]:
        flags.append("special_schedule")
    else:
        if item["amount"] is None:
            flags.append("amount_missing")
        if timing_conflict or (not any(item["slots"].values()) and not item["as_needed"]):
            flags.append("timing_missing")
        if item["duration_days"] is None and not item["continue"] and not item["as_needed"]:
            flags.append("duration_missing")
    item["flags"] = flags


# ---------------------------------------------------------------- unused words

def _unused_runs(tokens: list) -> list:
    bad = [not t.used and t.key not in _FILLERS for t in tokens]
    changed = True
    while changed:
        changed = False
        for i, t in enumerate(tokens):
            if bad[i] or t.used:
                continue
            if (i > 0 and bad[i - 1]) or (i + 1 < len(tokens) and bad[i + 1]):
                bad[i] = changed = True
    runs, current = [], []
    for t, is_bad in zip(tokens, bad):
        if is_bad:
            current.append(t.text)
        elif current:
            runs.append(" ".join(current))
            current = []
    if current:
        runs.append(" ".join(current))
    return runs


# ---------------------------------------------------------------- entry point

def parse(text: str) -> dict:
    items, unused = [], []
    if not text or not text.strip():
        return {"items": items, "unused": unused}

    for segment in _segments(_normalise(text)):
        for group in (g for part in _split_on_commas(segment)
                      for g in _split_on_joining(_tokenise(part))):
            group = _strip_leading(group)
            source = " ".join(t.text for t in group)
            if len(items) >= MAX_ITEMS:
                unused.append(source)
                continue
            item = _read_segment(group, len(items) + 1, source)
            if item is None:
                unused.append(source)
                continue
            items.append(item)
            unused.extend(_unused_runs(group))
    return {"items": items, "unused": unused}
