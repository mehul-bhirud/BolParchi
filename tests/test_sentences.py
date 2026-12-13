"""Sentence assembly tests: S1-S10 (docs/product/language-templates.md) and docs/testing/test-plan.md section 2.3."""
import json
import re
import unicodedata

import pytest

from app.sentences import (
    LANGUAGES, check_question, closing_line, dose_phrase, medicine_lines, opening_line, ui_text,
)
from tests.conftest import make_item

TAB = dict(amount=1.0, unit="tablet", unit_source="said")


def lines(item, lang):
    return medicine_lines(item, lang)


# ---- Fixtures S1-S8, S10 ----

S1_ITEM = dict(n=1, name_heard="Pan 40", slots=["morning"], food="empty_stomach", duration_days=5, **TAB)
S2_ITEM = dict(n=2, name_heard="Augmentin 625", slots=["morning", "night"], food="after", duration_days=5, **TAB)
S3_ITEM = dict(n=3, name_heard="Crocin 650", as_needed=True, as_needed_reason="fever", max_per_day=3, **TAB)
S4_ITEM = dict(n=1, name_heard="Ascoril syrup", amount=10.0, unit="ml", unit_source="said",
               slots=["morning", "afternoon", "night"], duration_days=5)
S5_ITEM = dict(n=1, name_heard="Montair LC", slots=["night"], bedtime=True, duration_days=10, **TAB)
S6_ITEM = dict(n=1, name_heard="Telma 40", amount=1.0, unit="tablet", unit_source="list",
               slots=["morning"], **{"continue": True})
S7_ITEM = dict(n=2, name_heard="Folitrax 10", special=True)
S8_ITEM = dict(n=1, name_heard="Pan 40", slots=["morning"], not_said=["duration_days"], **TAB)
S10_ITEM = dict(n=1, name_heard="", slots=["morning"], food="empty_stomach", duration_days=5, **TAB)

SPECIAL_EN = "This medicine has a special schedule. Please ask your doctor or chemist."
SPECIAL_HI = "इस दवा का तरीका अलग है। डॉक्टर या केमिस्ट से पूछ लें।"

FIXTURES = [
    ("S1", S1_ITEM, "en", ["Medicine number one: Pan 40.", "One tablet, in the morning.", "On an empty stomach.", "For 5 days."]),
    ("S1", S1_ITEM, "hi", ["दवा नंबर एक: Pan 40।", "एक गोली, सुबह।", "खाली पेट।", "5 दिन तक।"]),
    ("S1", S1_ITEM, "mr", ["औषध क्रमांक एक: Pan 40.", "एक गोळी, सकाळी.", "उपाशी पोटी.", "5 दिवस."]),
    ("S1", S1_ITEM, "bn", ["ওষুধ নম্বর এক: Pan 40।", "একটি ট্যাবলেট, সকালে।", "খালি পেটে।", "5 দিন।"]),
    ("S2", S2_ITEM, "en", ["Medicine number two: Augmentin 625.", "One tablet, in the morning and at night.", "After food.", "For 5 days."]),
    ("S2", S2_ITEM, "hi", ["दवा नंबर दो: Augmentin 625।", "एक गोली, सुबह और रात को।", "खाना खाने के बाद।", "5 दिन तक।"]),
    ("S3", S3_ITEM, "en", ["Medicine number three: Crocin 650.", "One tablet.", "Only when there is fever.", "Not more than three in a day."]),
    ("S3", S3_ITEM, "hi", ["दवा नंबर तीन: Crocin 650।", "एक गोली।", "सिर्फ़ बुखार होने पर।", "दिन में तीन से ज़्यादा नहीं।"]),
    ("S4", S4_ITEM, "en", ["Medicine number one: Ascoril syrup.", "10 ml, in the morning, in the afternoon and at night.", "For 5 days."]),
    ("S4", S4_ITEM, "hi", ["दवा नंबर एक: Ascoril syrup।", "10 एम एल, सुबह, दोपहर और रात को।", "5 दिन तक।"]),
    ("S5", S5_ITEM, "en", ["Medicine number one: Montair LC.", "One tablet, at night before sleeping.", "For 10 days."]),
    ("S5", S5_ITEM, "hi", ["दवा नंबर एक: Montair LC।", "एक गोली, रात को सोने से पहले।", "10 दिन तक।"]),
    ("S6", S6_ITEM, "en", ["Medicine number one: Telma 40.", "One tablet, in the morning.", "Keep taking this every day."]),
    ("S6", S6_ITEM, "hi", ["दवा नंबर एक: Telma 40।", "एक गोली, सुबह।", "यह दवा रोज़ जारी रखनी है।"]),
    ("S7", S7_ITEM, "en", ["Medicine number two: Folitrax 10.", SPECIAL_EN]),
    ("S7", S7_ITEM, "hi", ["दवा नंबर दो: Folitrax 10।", SPECIAL_HI]),
    ("S8", S8_ITEM, "en", ["Medicine number one: Pan 40.", "One tablet, in the morning."]),
    ("S10", S10_ITEM, "en", ["Medicine number one.", "One tablet, in the morning.", "On an empty stomach.", "For 5 days."]),
    ("S10", S10_ITEM, "hi", ["दवा नंबर एक।", "एक गोली, सुबह।", "खाली पेट।", "5 दिन तक।"]),
]


@pytest.mark.parametrize("fid,item,lang,expected", FIXTURES, ids=[f"{f[0]}-{f[2]}" for f in FIXTURES])
def test_fixture_lines(fid, item, lang, expected):
    assert lines(make_item(**item), lang) == expected


# ---- Opening lines, S9 ----

OPENINGS = {
    ("en", "clinician"): "Your medicines, as told by your doctor.",
    ("en", "family_confirmed"): "Your medicines. Your family wrote this down and checked it with the doctor or chemist.",
    ("en", "family_unconfirmed"): "Your medicines. Your family wrote this from memory. Please check once with your doctor or chemist.",
    ("hi", "clinician"): "आपकी दवाइयाँ, जैसा डॉक्टर ने बताया।",
    ("hi", "family_confirmed"): "आपकी दवाइयाँ। परिवार ने लिखा है और डॉक्टर या केमिस्ट से जाँच लिया है।",
    ("hi", "family_unconfirmed"): "आपकी दवाइयाँ। परिवार ने याद से लिखा है। एक बार डॉक्टर या केमिस्ट से जाँच लें।",
    ("mr", "clinician"): "तुमची औषधे, डॉक्टरांनी सांगितल्याप्रमाणे.",
    ("mr", "family_confirmed"): "तुमची औषधे. कुटुंबाने लिहिले आहे आणि डॉक्टर किंवा केमिस्टकडून तपासले आहे.",
    ("mr", "family_unconfirmed"): "तुमची औषधे. कुटुंबाने आठवणीने लिहिले आहे. एकदा डॉक्टर किंवा केमिस्टकडून तपासून घ्या.",
    ("bn", "clinician"): "আপনার ওষুধ, ডাক্তার যেমন বলেছেন।",
    ("bn", "family_confirmed"): "আপনার ওষুধ। পরিবার লিখেছে এবং ডাক্তার বা কেমিস্টের কাছে মিলিয়ে নিয়েছে।",
    ("bn", "family_unconfirmed"): "আপনার ওষুধ। পরিবার মনে করে লিখেছে। একবার ডাক্তার বা কেমিস্টের কাছে মিলিয়ে নিন।",
}

CLOSINGS = {
    "en": "If anything is unclear, ask your doctor or chemist.",
    "hi": "कुछ समझ न आए तो डॉक्टर या केमिस्ट से पूछ लें।",
    "mr": "काही समजले नाही तर डॉक्टर किंवा केमिस्टला विचारा.",
    "bn": "কিছু না বুঝলে ডাক্তার বা কেমিস্টকে জিজ্ঞাসা করুন।",
}

UI = {
    ("right", "en"): "Correct.", ("right", "hi"): "सही।", ("right", "mr"): "बरोबर.", ("right", "bn"): "ঠিক।",
    ("wrong", "en"): "Listen once more.", ("wrong", "hi"): "एक बार फिर सुनिए।",
    ("wrong", "mr"): "पुन्हा एकदा ऐका.", ("wrong", "bn"): "আর একবার শুনুন।",
    ("no_voice", "en"): "Sound is not available on this phone.",
    ("no_voice", "hi"): "इस फ़ोन में आवाज़ उपलब्ध नहीं है।",
    ("no_voice", "mr"): "या फोनमध्ये आवाज उपलब्ध नाही.",
    ("no_voice", "bn"): "এই ফোনে শব্দ পাওয়া যাচ্ছে না।",
    ("not_found", "en"): "This card was not found.", ("not_found", "hi"): "यह पर्ची नहीं मिली।",
    ("not_found", "mr"): "ही पर्ची सापडली नाही.", ("not_found", "bn"): "এই পর্চি পাওয়া যায়নি।",
}


def test_languages_constant():
    assert tuple(LANGUAGES) == ("hi", "mr", "en", "bn")


@pytest.mark.parametrize("lang,source", list(OPENINGS), ids=[f"{l}-{s}" for l, s in OPENINGS])
def test_opening_line_exact(lang, source):
    assert opening_line(lang, source) == OPENINGS[(lang, source)]


def test_s9_hindi_family_unconfirmed_opening():
    assert opening_line("hi", "family_unconfirmed") == (
        "आपकी दवाइयाँ। परिवार ने याद से लिखा है। एक बार डॉक्टर या केमिस्ट से जाँच लें।")


@pytest.mark.parametrize("lang", list(CLOSINGS))
def test_closing_line_exact(lang):
    assert closing_line(lang) == CLOSINGS[lang]


@pytest.mark.parametrize("key,lang", list(UI), ids=[f"{k}-{l}" for k, l in UI])
def test_ui_text_exact(key, lang):
    assert ui_text(key, lang) == UI[(key, lang)]


# ---- Slot joining ----

SLOT_WORDS = {
    "en": dict(morning="in the morning", afternoon="in the afternoon", evening="in the evening", night="at night", join="and"),
    "hi": dict(morning="सुबह", afternoon="दोपहर", evening="शाम", night="रात को", join="और"),
    "mr": dict(morning="सकाळी", afternoon="दुपारी", evening="संध्याकाळी", night="रात्री", join="आणि"),
    "bn": dict(morning="সকালে", afternoon="দুপুরে", evening="সন্ধ্যায়", night="রাতে", join="এবং"),
}
AMOUNT_UNIT = {"en": "One tablet", "hi": "एक गोली", "mr": "एक गोळी", "bn": "একটি ট্যাবলেট"}
END = {"en": ".", "hi": "।", "mr": ".", "bn": "।"}
ORDER = ["morning", "afternoon", "evening", "night"]
SLOT_SETS = [
    ["morning"], ["evening"], ["morning", "night"], ["afternoon", "evening"],
    ["morning", "afternoon", "night"], ["morning", "afternoon", "evening", "night"],
]


def join_slots(lang, slots):
    w = SLOT_WORDS[lang]
    phrases = [w[s] for s in ORDER if s in slots]
    if len(phrases) == 1:
        return phrases[0]
    return ", ".join(phrases[:-1]) + f" {w['join']} " + phrases[-1]


@pytest.mark.parametrize("lang", ["en", "hi", "mr", "bn"])
@pytest.mark.parametrize("slots", SLOT_SETS, ids=["+".join(s) for s in SLOT_SETS])
def test_slot_joining(lang, slots):
    item = make_item(n=1, name_heard="Pan 40", slots=slots, **TAB)
    out = lines(item, lang)
    assert out[1] == f"{AMOUNT_UNIT[lang]}, {join_slots(lang, slots)}{END[lang]}"


def test_slot_joining_english_explicit():
    def one(slots):
        return lines(make_item(name_heard="Pan 40", slots=slots, **TAB), "en")[1]
    assert one(["morning"]) == "One tablet, in the morning."
    assert one(["morning", "night"]) == "One tablet, in the morning and at night."
    assert one(["morning", "afternoon", "night"]) == "One tablet, in the morning, in the afternoon and at night."
    assert one(["morning", "afternoon", "evening", "night"]) == (
        "One tablet, in the morning, in the afternoon, in the evening and at night.")


def test_slots_given_out_of_order_still_join_in_day_order():
    item = make_item(name_heard="Pan 40", slots={"night": True, "morning": True}, **TAB)
    assert lines(item, "en")[1] == "One tablet, in the morning and at night."


# ---- Other line rules ----

@pytest.mark.parametrize("lang", ["en", "hi", "mr", "bn"])
def test_special_item_gives_exactly_two_lines(lang):
    item = make_item(n=2, name_heard="Folitrax 10", special=True, slots=["morning"], food="after",
                     duration_days=5, **TAB)
    out = lines(item, lang)
    assert len(out) == 2
    assert "Folitrax 10" in out[0]


@pytest.mark.parametrize("lang", ["en", "hi", "mr", "bn"])
def test_special_private_item_gives_number_only_and_special(lang):
    out = lines(make_item(n=2, name_heard="", special=True), lang)
    assert len(out) == 2


def test_special_lines_all_languages():
    assert lines(make_item(n=2, name_heard="Folitrax 10", special=True), "mr")[1] == (
        "या औषधाची पद्धत वेगळी आहे. डॉक्टर किंवा केमिस्टला विचारा.")
    assert lines(make_item(n=2, name_heard="Folitrax 10", special=True), "bn")[1] == (
        "এই ওষুধের নিয়ম আলাদা। ডাক্তার বা কেমিস্টকে জিজ্ঞাসা করুন।")


def test_not_said_omits_line_even_when_value_present():
    # docs/architecture/module-interfaces.md does not name the not_said keys; the item field name
    # ("duration_days") is assumed.
    item = make_item(name_heard="Pan 40", slots=["morning"], duration_days=5,
                     not_said=["duration_days"], **TAB)
    assert lines(item, "en") == ["Medicine number one: Pan 40.", "One tablet, in the morning."]


def test_empty_data_lines_are_omitted():
    item = make_item(name_heard="Pan 40", **TAB)
    assert lines(item, "en") == ["Medicine number one: Pan 40.", "One tablet."]


def test_times_only_when_no_amount():
    item = make_item(name_heard="Pan 40", slots=["morning", "night"])
    assert lines(item, "en")[1] == "In the morning and at night."


def test_english_first_word_of_every_line_is_capitalised():
    for _, item, lang, _exp in FIXTURES:
        if lang != "en":
            continue
        for line in lines(make_item(**item), "en"):
            assert line[0].isupper() or not line[0].isalpha(), line


@pytest.mark.parametrize(
    "food,en,hi,mr,bn",
    [
        ("empty_stomach", "On an empty stomach.", "खाली पेट।", "उपाशी पोटी.", "খালি পেটে।"),
        ("before", "Before food.", "खाना खाने से पहले।", "जेवणाआधी.", "খাওয়ার আগে।"),
        ("after", "After food.", "खाना खाने के बाद।", "जेवणानंतर.", "খাওয়ার পরে।"),
        ("with", "With food.", "खाने के साथ।", "जेवणासोबत.", "খাবারের সাথে।"),
    ],
)
def test_food_lines(food, en, hi, mr, bn):
    for lang, exp in zip(("en", "hi", "mr", "bn"), (en, hi, mr, bn)):
        out = lines(make_item(name_heard="Pan 40", food=food), lang)
        assert out == [lines(make_item(name_heard="Pan 40"), lang)[0], exp]


@pytest.mark.parametrize(
    "reason,en,hi,mr,bn",
    [
        ("fever", "when there is fever", "बुखार होने पर", "ताप आल्यावर", "জ্বর হলে"),
        ("pain", "when there is pain", "दर्द होने पर", "दुखत असेल तेव्हा", "ব্যথা হলে"),
        ("acidity", "when there is acidity", "एसिडिटी होने पर", "ॲसिडिटी झाल्यावर", "অ্যাসিডিটি হলে"),
        ("cough", "when there is cough", "खाँसी होने पर", "खोकला आल्यावर", "কাশি হলে"),
        ("vomiting", "when there is vomiting", "उल्टी होने पर", "उलटी झाल्यावर", "বমি হলে"),
    ],
)
def test_as_needed_reason_lines(reason, en, hi, mr, bn):
    item = make_item(name_heard="Crocin 650", as_needed=True, as_needed_reason=reason)
    assert lines(item, "en")[1] == f"Only {en}."
    assert lines(item, "hi")[1] == f"सिर्फ़ {hi}।"
    assert lines(item, "mr")[1] == f"फक्त {mr}."
    assert lines(item, "bn")[1] == f"শুধু {bn}।"


def test_as_needed_without_reason():
    item = make_item(name_heard="Crocin 650", as_needed=True)
    assert lines(item, "en")[1] == "Only when needed."
    assert lines(item, "hi")[1] == "सिर्फ़ ज़रूरत पड़ने पर।"
    assert lines(item, "mr")[1] == "फक्त गरज असेल तेव्हा."
    assert lines(item, "bn")[1] == "শুধু দরকার হলে।"


def test_daily_limit_all_languages_and_bengali_plain_numeral():
    item = make_item(name_heard="Crocin 650", as_needed=True, max_per_day=3)
    assert lines(item, "en")[-1] == "Not more than three in a day."
    assert lines(item, "hi")[-1] == "दिन में तीन से ज़्यादा नहीं।"
    assert lines(item, "mr")[-1] == "दिवसातून तीन पेक्षा जास्त नाही."
    assert lines(item, "bn")[-1] == "দিনে তিন বারের বেশি নয়।"


def test_card_position_number_words_bengali_plain():
    assert lines(make_item(n=2, name_heard=""), "bn")[0] == "ওষুধ নম্বর দুই।"
    assert lines(make_item(n=2, name_heard=""), "mr")[0] == "औषध क्रमांक दोन."


def test_duration_one_day():
    item = make_item(name_heard="Pan 40", duration_days=1)
    assert lines(item, "en")[1] == "For 1 day."
    assert lines(item, "hi")[1] == "1 दिन।"
    assert lines(item, "mr")[1] == "1 दिवस."
    assert lines(item, "bn")[1] == "1 দিন।"


def test_continue_line_all_languages():
    item = make_item(name_heard="Pan 40", **{"continue": True})
    assert lines(item, "mr")[1] == "हे औषध रोज चालू ठेवायचे आहे."
    assert lines(item, "bn")[1] == "এই ওষুধ রোজ চালিয়ে যেতে হবে।"


# ---- Amount rules (docs/architecture/module-interfaces.md section 5) ----

def test_english_plural_when_amount_greater_than_one():
    assert lines(make_item(name_heard="Pan 40", amount=2.0, unit="tablet"), "en")[1] == "Two tablets."
    assert lines(make_item(name_heard="Pan 40", amount=1.0, unit="tablet"), "en")[1] == "One tablet."
    assert lines(make_item(name_heard="Pan 40", amount=2.0, unit="capsule"), "en")[1] == "Two capsules."


def test_ml_amount_in_digits_without_trailing_point_zero_and_never_plural():
    assert lines(make_item(name_heard="X", amount=5.0, unit="ml"), "en")[1] == "5 ml."
    assert lines(make_item(name_heard="X", amount=2.5, unit="ml"), "en")[1] == "2.5 ml."
    assert lines(make_item(name_heard="X", amount=2.0, unit="ml"), "hi")[1] == "2 एम एल।"


def test_half_forms_only_for_tablet():
    assert lines(make_item(name_heard="Pan 40", amount=0.5, unit="tablet"), "en")[1] == "Half tablet."
    assert lines(make_item(name_heard="Pan 40", amount=0.5, unit="tablet"), "hi")[1] == "आधी गोली।"
    assert lines(make_item(name_heard="Pan 40", amount=1.5, unit="tablet"), "hi")[1] == "डेढ़ गोली।"
    assert lines(make_item(name_heard="Pan 40", amount=2.5, unit="tablet"), "en")[1] == "Two and a half tablets."
    # docs/product/language-templates.md section 5.1 says to use digits (0.5) for non-tablet units;
    # the exact digit string is asserted as "0.5".
    assert lines(make_item(name_heard="X", amount=0.5, unit="spoon"), "en")[1].startswith("0.5 ")


def test_amount_outside_number_table_uses_digits():
    assert lines(make_item(name_heard="Pan 40", amount=12.0, unit="tablet"), "en")[1] == "12 tablets."
    assert lines(make_item(name_heard="Pan 40", amount=12.0, unit="tablet"), "hi")[1] == "12 गोली।"


def test_amount_without_unit_is_spoken_alone():
    # docs/product/language-templates.md section 5.2: if an item arrives with an amount and no unit, speak the amount alone.
    out = lines(make_item(name_heard="Pan 40", amount=1.0, slots=["morning"]), "en")
    assert out[1] == "One, in the morning."


# ---- Errors ----

@pytest.mark.parametrize("fn", [
    lambda: medicine_lines(make_item(name_heard="Pan 40"), "fr"),
    lambda: opening_line("fr", "clinician"),
    lambda: closing_line("fr"),
    lambda: ui_text("right", "fr"),
    lambda: check_question(1, "fr"),
])
def test_unknown_language_raises_value_error(fn):
    with pytest.raises(ValueError):
        fn()


def test_unknown_source_raises_value_error():
    with pytest.raises(ValueError):
        opening_line("en", "stranger")


# ---- Guard: no text outside the pattern files, the name, and digits ----

def _leaves(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from _leaves(v)
    elif isinstance(node, list):
        for v in node:
            yield from _leaves(v)


def _pattern_text(repo_root, lang):
    path = repo_root / "app" / "patterns" / f"{lang}.json"
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return unicodedata.normalize("NFC", "\n".join(_leaves(data)))


GUARD_ITEMS = [
    S1_ITEM, S2_ITEM, S3_ITEM, S4_ITEM, S5_ITEM, S6_ITEM, S7_ITEM, S8_ITEM, S10_ITEM,
    dict(n=4, name_heard="Pan 40", amount=2.0, unit="tablet", slots=["morning", "afternoon", "evening", "night"],
         food="before", duration_days=1),
    dict(n=5, name_heard="Syrup X", amount=2.5, unit="ml", food="with", as_needed=True, as_needed_reason="pain"),
    dict(n=6, name_heard="Y", amount=0.5, unit="tablet", food="after", as_needed=True, max_per_day=2),
    dict(n=7, name_heard="Z", as_needed=True, as_needed_reason="vomiting"),
]


@pytest.mark.parametrize("lang", ["en", "hi", "mr", "bn"])
def test_every_line_word_comes_from_pattern_file(repo_root, lang):
    corpus = _pattern_text(repo_root, lang)
    sources = ["clinician", "family_confirmed", "family_unconfirmed"]
    for item_kw in GUARD_ITEMS:
        item = make_item(**item_kw)
        name = item["name_heard"]
        out = list(lines(item, lang))
        if item_kw is GUARD_ITEMS[0]:
            out += [opening_line(lang, s) for s in sources] + [closing_line(lang)]
        for line in out:
            text = unicodedata.normalize("NFC", line)
            if name:
                text = text.replace(name, " ")
            text = re.sub(r"\d+(\.\d+)?", " ", text)
            for word in re.split(r"\s+", text):
                word = word.strip(".,:;।?!")
                if word:
                    assert word in corpus, f"{lang}: {word!r} (line {line!r}) not in pattern file"


@pytest.mark.parametrize("lang,one,two", [
    ("en", "one tablet", "two capsules"),
    ("hi", "एक गोली", "दो कैप्सूल"),
    ("mr", "एक गोळी", "दोन कॅप्सूल"),
    ("bn", "একটি ট্যাবলেট", "দুটি ক্যাপসুল"),
])
def test_dose_phrase(lang, one, two):
    assert dose_phrase(dict(amount=1.0, unit="tablet"), lang) == one
    assert dose_phrase(dict(amount=2.0, unit="capsule"), lang) == two


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("unit", ["Tablets", "sachet", "", None])
def test_dose_phrase_never_prints_none_for_an_unknown_unit(lang, unit):
    phrase = dose_phrase(dict(amount=1.0, unit=unit), lang)
    assert "None" not in phrase and phrase.strip()
