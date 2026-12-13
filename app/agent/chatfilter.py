"""Chat line filter: a model line is kept only if it carries no digit, number, dose, unit, time or medicine word."""
import json
import pathlib
import unicodedata

from app import vocab
from app.vocab import fold

MAX_LEN = 120
_PREFIX_MIN = 4
_NUMBER_WORDS = {fold(w) for words in vocab.NUMBER_WORDS.values() for w in words}
_PATTERNS = pathlib.Path(__file__).resolve().parent.parent / "patterns"
_TABLES = ("numbers", "numbers_initial", "numbers_count")


def _pattern_number_words():
    out = set()
    for path in _PATTERNS.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        for table in _TABLES:
            for value in (data.get(table) or {}).values():
                out.update(tokens(value))
    return out


_COUNTERS = ("টি", "টা", "টে", "টো")


def _with_counters(words):
    """Add Bengali counted forms (দুটো, তিনটি); the two spells its stem without the final ি."""
    extra = set()
    for w in words:
        if any("\u0980" <= c <= "\u09ff" for c in w):
            stems = {w, w.removesuffix("\u0987")}
            extra |= {st + c for st in stems for c in _COUNTERS}
    return words | extra



def tokens(text):
    """Folded word tokens; letters, marks and numbers stay, everything else splits."""
    out, cur = [], []
    for ch in unicodedata.normalize("NFC", text):
        if unicodedata.category(ch)[0] in "LMN":
            cur.append(ch)
        elif cur:
            out.append(fold("".join(cur)))
            cur = []
    if cur:
        out.append(fold("".join(cur)))
    return out


# Frequency, multiplier, number, dose, unit and time words that could hint at a dose.
_EXTRA_WORDS = """
once twice thrice double doubled triple tripled half halves dozen single couple pair
zero eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen
twenty thirty forty fifty sixty seventy eighty ninety hundred
dose doses dosage tablet tablets pill pills capsule capsules medicine medicines
spoon spoons spoonful drop drops puff puffs ml mg
tonight tomorrow morning noon afternoon evening night nights bedtime daily everyday hourly hours
baar bar dugna dugni dugnaa tigna tiguna aadha aadhi adha goli goliyan dawai dawa baje ghanta
raat subah shaam dopahar savere
बार दुगना दुगनी तिगुना आधा आधी गोली गोलियां दवा दवाई बजे घंटा रात सुबह शाम दोपहर सवेरे
दोनदा तीनदा एकदा वेळा पट दुप्पट निम्मी अर्धी गोळी गोळ्या औषध वाजता सकाळी दुपारी रात्री संध्याकाळी
বার বারে দুবার দুইবার তিনবার একবার দ্বিগুণ অর্ধেক আধা বড়ি ট্যাবলেট ওষুধ টায় সকালে দুপুরে রাতে সন্ধ্যায়
"""


def _vocab_words():
    """Unit and time-of-day words from the vocabulary and pattern tables."""
    out = set()
    for words in vocab.UNIT_WORDS.values():
        for w in words:
            out.update(tokens(w))
    for words in vocab.SLOT_PHRASES.values():
        for w in words:
            out.update(tokens(w))
    for path in _PATTERNS.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        for entry in (data.get("units") or {}).values():
            for w in (entry.values() if isinstance(entry, dict) else [entry]):
                out.update(tokens(w))
        for key, w in (data.get("slots") or {}).items():
            if key != "join":
                out.update(tokens(w))
    return out


_NUMBER_WORDS = _with_counters(_NUMBER_WORDS | _pattern_number_words()
                               | set(tokens(_EXTRA_WORDS)) | _vocab_words())


def _name_forms(name):
    toks = [t for t in tokens(name or "") if not any(unicodedata.category(c)[0] == "N" for c in t)]
    forms = {t for t in toks if len(t) >= 3}
    if toks:
        forms.add("".join(toks))
    return forms


def names_for(regimen_items, drugs):
    """Folded names to block: the regimen's own names plus every brand, generic and alias."""
    names = set()
    for item in regimen_items:
        for key in ("name_heard", "name_core", "name_matched", "generic"):
            names |= _name_forms(item.get(key))
    for d in drugs:
        for value in (d["brand"], d["generic"], *d.get("aliases", []),
                      d.get("spoken_hi"), d.get("spoken_bn")):
            names |= _name_forms(value)
    return names


def accept(line, names, lang):
    """Return the stripped line, or None when it could leak a fact. Never edits the line."""
    text = (line or "").strip()
    if not text or len(text) > MAX_LEN:
        return None
    if any(unicodedata.category(ch)[0] == "N" for ch in text):
        return None
    for tok in tokens(text):
        if tok in _NUMBER_WORDS or tok in names:
            return None
        if any(len(n) >= _PREFIX_MIN and tok.startswith(n) for n in names):
            return None
    return text
