"""Reader tests: fixtures F1-F25 from docs/03-parser-spec.md section 7, plus 06 section 2.1 extras.

Fixtures marked "after matching" (F5, F14, F24) and F11 (name matched) also run through
app.pipeline.read_text with the seed drug list.
"""
import pytest

from app.pipeline import read_text
from app.reader import parse

S = frozenset


def E(**kw):
    """Expected item fields; unlisted fields are empty or false (spec section 7)."""
    base = dict(
        n=1, name_heard="", name_core="", strength=None, form=None, amount=None,
        unit=None, unit_source=None, slots=S(), bedtime=False, food=None,
        duration_days=None, cont=False, as_needed=False, as_needed_reason=None,
        max_per_day=None, special=False, flags=S(),
    )
    base.update(kw)
    return base


def view(item):
    return dict(
        n=item["n"], name_heard=item["name_heard"], name_core=item["name_core"],
        strength=item["strength"], form=item["form"], amount=item["amount"],
        unit=item["unit"], unit_source=item["unit_source"],
        slots=S(k for k, v in item["slots"].items() if v), bedtime=item["bedtime"],
        food=item["food"], duration_days=item["duration_days"], cont=item["continue"],
        as_needed=item["as_needed"], as_needed_reason=item["as_needed_reason"],
        max_per_day=item["max_per_day"], special=item["special"], flags=S(item["flags"]),
    )


def assert_item(item, expected):
    got = view(item)
    exp = dict(expected)
    exp_amount = exp.pop("amount")
    got_amount = got.pop("amount")
    if exp_amount is None:
        assert got_amount is None
    else:
        assert got_amount == pytest.approx(exp_amount)
    assert got == exp
    assert set(item["slots"]) == {"morning", "afternoon", "evening", "night"}


M, A, EV, N = "morning", "afternoon", "evening", "night"

F1 = E(name_heard="Pan 40", name_core="Pan", strength="40", form="tablet", amount=1,
       unit="tablet", unit_source="said", slots=S({M}), food="empty_stomach", duration_days=5)
F2 = E(name_heard="Azee 500", name_core="Azee", strength="500", form="tablet", amount=1,
       unit="tablet", unit_source="said", slots=S({N}), food="after", duration_days=3)

# (id, text, expected items, expected unused) for reader-only fixtures.
READER_FIXTURES = [
    ("F1", "Pan 40 ek goli subah khali pet 5 din.", [F1], []),
    ("F2", "Azee 500 ek goli raat khane ke baad 3 din.", [F2], []),
    ("F3", "Pan 40 ek goli subah khali pet 5 din. Azee 500 ek goli raat khane ke baad 3 din.",
     [F1, dict(F2, n=2)], []),
    ("F4", "Crocin 650 ek goli bukhar ho to, din mein teen se zyada nahi.",
     [E(name_heard="Crocin 650", name_core="Crocin", strength="650", form="tablet", amount=1,
        unit="tablet", unit_source="said", as_needed=True, as_needed_reason="fever",
        max_per_day=3)], []),
    ("F6", "Glycomet 500 BD khane ke baad continue.",
     [E(name_heard="Glycomet 500", name_core="Glycomet", strength="500", slots=S({M, N}),
        food="after", cont=True, flags=S({"amount_missing"}))], []),
    ("F7", "Augmentin 625 one tablet twice a day after food for 5 days.",
     [E(name_heard="Augmentin 625", name_core="Augmentin", strength="625", form="tablet",
        amount=1, unit="tablet", unit_source="said", slots=S({M, N}), food="after",
        duration_days=5)], []),
    ("F8", "Ascoril syrup 10 ml teen baar 5 din.",
     [E(name_heard="Ascoril syrup", name_core="Ascoril", form="syrup", amount=10, unit="ml",
        unit_source="said", slots=S({M, A, N}), duration_days=5)], []),
    ("F9", "Montair LC ek goli sone se pehle 10 din.",
     [E(name_heard="Montair LC", name_core="Montair LC", form="tablet", amount=1,
        unit="tablet", unit_source="said", slots=S({N}), bedtime=True, duration_days=10)], []),
    ("F10", "Amlong 5 aadhi goli subah roz.",
     [E(name_heard="Amlong 5", name_core="Amlong", strength="5", form="tablet", amount=0.5,
        unit="tablet", unit_source="said", slots=S({M}), cont=True)], []),
    ("F12", "Folitrax 10 hafte mein ek baar somvar ko.",
     [E(name_heard="Folitrax 10", name_core="Folitrax", strength="10", special=True,
        flags=S({"special_schedule"}))], []),
    ("F13", "Shelcal 500 ek goli dopahar khane ke baad 1 mahina.",
     [E(name_heard="Shelcal 500", name_core="Shelcal", strength="500", form="tablet",
        amount=1, unit="tablet", unit_source="said", slots=S({A}), food="after",
        duration_days=30)], []),
    ("F15", "Pan 40 ek goli subah khali pet.",
     [dict(F1, duration_days=None, flags=S({"duration_missing"}))], []),
    ("F16", "Pan 40 ek goli subah 5 din, thanda paani mat dena.",
     [dict(F1, food=None)], ["thanda paani mat dena"]),
    ("F17", "Dolo 650 ek goli OD 3 din.",
     [E(name_heard="Dolo 650", name_core="Dolo", strength="650", form="tablet", amount=1,
        unit="tablet", unit_source="said", duration_days=3, flags=S({"timing_missing"}))], []),
    ("F18", "Asthalin inhaler 2 puff subah shaam roz.",
     [E(name_heard="Asthalin inhaler", name_core="Asthalin", form="inhaler", amount=2,
        unit="puff", unit_source="said", slots=S({M, EV}), cont=True)], []),
    ("F19", "Calpol 5 ml din mein teen baar 3 din.",
     [E(name_heard="Calpol", name_core="Calpol", form="syrup", amount=5, unit="ml",
        unit_source="said", slots=S({M, A, N}), duration_days=3)], []),
    ("F20", "Namaste, kaise hain aap.", [], ["Namaste kaise hain aap"]),
    ("F21", "Becosules ek capsule subah 1-0-1 15 din.",
     [E(name_heard="Becosules", name_core="Becosules", form="capsule", amount=1,
        unit="capsule", unit_source="said", duration_days=15,
        flags=S({"timing_missing"}))], []),
    ("F22", "Omez 20 ek goli khane se pehle subah 2 hafte.",
     [E(name_heard="Omez 20", name_core="Omez", strength="20", form="tablet", amount=1,
        unit="tablet", unit_source="said", slots=S({M}), food="before", duration_days=14)], []),
    ("F23", "Glycomet 500 2-0-1 roz.",
     [E(name_heard="Glycomet 500", name_core="Glycomet", strength="500", slots=S({M, N}),
        cont=True, special=True, flags=S({"special_schedule"}))], []),
    ("F25", "Glycomet 500 do baar subah aur shaam khane ke baad roz.",
     [E(name_heard="Glycomet 500", name_core="Glycomet", strength="500", slots=S({M, EV}),
        food="after", cont=True, flags=S({"amount_missing"}))], []),
]

# F16 expectation above: the spec row lists no food; F1 has khali pet, so food stays empty.
# (dict(F1, food=None) encodes that.)

# Reader-level view of the "after matching" fixtures: the reader leaves unit empty, raises no unit_missing.
F5_TEXT = "Telma 40 1-0-0 roz."
F14_TEXT = "Zifi 200 1-0-1 khane ke baad 5 din."
F24_TEXT = "Xyzolam 1-0-1 5 din."
F5_READER = E(name_heard="Telma 40", name_core="Telma", strength="40", amount=1,
              slots=S({M}), cont=True)
F14_READER = E(name_heard="Zifi 200", name_core="Zifi", strength="200", amount=1,
               slots=S({M, N}), food="after", duration_days=5)
F24_READER = E(name_heard="Xyzolam", name_core="Xyzolam", amount=1, slots=S({M, N}),
               duration_days=5)


@pytest.mark.parametrize("fid,text,items,unused", READER_FIXTURES, ids=[f[0] for f in READER_FIXTURES])
def test_reader_fixture(fid, text, items, unused):
    result = parse(text)
    assert len(result["items"]) == len(items)
    for got, exp in zip(result["items"], items):
        assert_item(got, exp)
    assert result["unused"] == unused


@pytest.mark.parametrize(
    "text,expected",
    [(F5_TEXT, F5_READER), (F14_TEXT, F14_READER), (F24_TEXT, F24_READER)],
    ids=["F5", "F14", "F24"],
)
def test_reader_alone_leaves_unit_empty_and_raises_no_unit_missing(text, expected):
    result = parse(text)
    assert len(result["items"]) == 1
    assert_item(result["items"][0], expected)
    assert "unit_missing" not in result["items"][0]["flags"]
    assert result["unused"] == []


def test_reader_leaves_matching_fields_at_defaults():
    item = parse("Pan 40 ek goli subah khali pet 5 din.")["items"][0]
    assert item["name_matched"] is None
    assert item["generic"] is None
    assert item["match_status"] is None
    assert item["match_options"] == []
    assert item["not_said"] == []


def test_f3_numbers_items_from_one_and_keeps_source_text():
    items = parse("Pan 40 ek goli subah khali pet 5 din. Azee 500 ek goli raat khane ke baad 3 din.")["items"]
    assert [i["n"] for i in items] == [1, 2]
    assert "Pan 40" in items[0]["source_text"]
    assert "Azee 500" in items[1]["source_text"]


# ---- After-matching fixtures: reader + matching through read_text ----

def test_f5_after_matching_unit_from_list(seed_drugs):
    result = read_text(F5_TEXT, seed_drugs)
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert_item(item, dict(F5_READER, form="tablet", unit="tablet", unit_source="list"))
    assert item["match_status"] == "matched"
    assert item["name_matched"] == "Telma"
    assert result["unused"] == []


def test_f14_after_matching_unit_from_list(seed_drugs):
    result = read_text(F14_TEXT, seed_drugs)
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert_item(item, dict(F14_READER, form="tablet", unit="tablet", unit_source="list"))
    assert item["match_status"] == "matched"
    assert item["name_matched"] == "Zifi"
    assert result["unused"] == []


def test_f24_after_matching_unit_missing_and_name_unmatched(seed_drugs):
    result = read_text(F24_TEXT, seed_drugs)
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert_item(item, dict(F24_READER, flags=S({"unit_missing", "name_unmatched"})))
    assert item["match_status"] == "unmatched"
    assert item["unit"] is None
    assert result["unused"] == []


def test_f11_devanagari_matches_pan_40(seed_drugs):
    result = read_text("पैन 40 एक गोली सुबह खाली पेट 5 दिन।", seed_drugs)
    assert len(result["items"]) == 1
    item = result["items"][0]
    expected = dict(F1, name_heard="पैन 40", name_core="पैन")
    assert_item(item, expected)
    assert item["match_status"] == "matched"
    assert item["name_matched"] == "Pan"
    assert item["generic"] == "Pantoprazole"
    assert result["unused"] == []


def test_f3_through_pipeline_has_no_flags(seed_drugs):
    result = read_text(
        "Pan 40 ek goli subah khali pet 5 din. Azee 500 ek goli raat khane ke baad 3 din.", seed_drugs)
    assert [S(i["flags"]) for i in result["items"]] == [S(), S()]
    assert [i["name_matched"] for i in result["items"]] == ["Pan", "Azee"]


# ---- Extra cases from 06 section 2.1 ----

def test_decimal_point_is_not_a_segment_end():
    # SPEC-QUESTION: "Syrup" is itself a form word, so the name would be empty; spec only
    # requires one item. Only segmentation and the fields are asserted.
    result = parse("Syrup 2.5 ml subah 3 din.")
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert item["amount"] == pytest.approx(2.5)
    assert item["unit"] == "ml"
    assert item["slots"]["morning"] is True
    assert item["duration_days"] == 3


def test_thirteen_segments_give_twelve_items_and_rest_unused():
    text = " ".join("Pan 40 ek goli subah 5 din." for _ in range(13))
    result = parse(text)
    assert len(result["items"]) == 12
    assert [i["n"] for i in result["items"]] == list(range(1, 13))
    assert len(result["unused"]) == 1
    assert result["unused"][0].strip(" .") == "Pan 40 ek goli subah 5 din"


def test_devanagari_digits_read_like_latin():
    result = parse("Pan ४० एक गोली सुबह ५ दिन।")
    assert len(result["items"]) == 1
    item = result["items"][0]
    assert item["strength"] == "40"
    assert item["amount"] == pytest.approx(1)
    assert item["unit"] == "tablet"
    assert item["slots"]["morning"] is True
    assert item["duration_days"] == 5


def test_mixed_script_reads_same_as_latin():
    mixed = parse("Pan 40 एक goli सुबह khali pet 5 din.")["items"]
    assert len(mixed) == 1
    assert_item(mixed[0], dict(F1, name_heard=mixed[0]["name_heard"]))


@pytest.mark.parametrize("text", ["", "   ", "\n", " \n \t "])
def test_empty_or_whitespace_text(text):
    assert parse(text) == {"items": [], "unused": []}


# ---- Review fixes: conflicting values must never be dropped silently.

def test_two_different_amounts_mark_special():
    item = parse("Pan 40 ek goli subah 2 goli shaam 5 din.")["items"][0]
    assert item["special"] is True
    assert "special_schedule" in item["flags"]


def test_same_amount_twice_is_fine():
    item = parse("Pan 40 ek goli subah ek goli shaam 5 din.")["items"][0]
    assert item["special"] is False and item["amount"] == 1


def test_two_durations_leave_duration_empty_and_flagged():
    result = parse("Pan 40 ek goli subah 5 din 7 din.")
    item = result["items"][0]
    assert item["duration_days"] is None
    assert "duration_missing" in item["flags"]
    assert any("7 din" in run for run in result["unused"])


def test_conflicting_food_is_not_guessed():
    result = parse("Pan 40 ek goli subah khane se pehle khane ke baad 5 din.")
    item = result["items"][0]
    assert item["food"] is None
    assert result["unused"], "conflicting food words must be shown to the speaker"


def test_duration_outside_range_is_not_read():
    result = parse("Pan 40 ek goli subah 2 saal.")
    assert result["items"][0]["duration_days"] is None
    result = parse("Pan 40 ek goli subah 0 din.")
    assert result["items"][0]["duration_days"] is None
    assert any("0 din" in run for run in result["unused"])


def test_fractional_days_are_not_rounded():
    result = parse("Pan 40 ek goli subah 1.5 din.")
    assert result["items"][0]["duration_days"] is None
    assert any("1.5 din" in run for run in result["unused"])


def test_conflicting_amounts_are_shown_as_unused():
    result = parse("Pan 40 ek goli subah 2 goli shaam 5 din.")
    assert result["items"][0]["special"] is True
    joined = " ".join(result["unused"])
    assert "ek goli" in joined and "2 goli" in joined


# ---- comma splitting and leading words ----

def test_comma_between_two_full_medicines_splits():
    items = parse("Pan 40 ek goli subah, Pan D ek goli raat")["items"]
    assert [i["name_core"] for i in items] == ["Pan", "Pan D"]


@pytest.mark.parametrize("text, name", [
    ("Dolo 650 ek goli subah, dopahar, raat", "Dolo"),
    ("Pan 40 subah, khali pet", "Pan"),
    ("Dolo, 650 ek goli subah", "Dolo"),
])
def test_comma_inside_one_medicine_does_not_split(text, name):
    items = parse(text)["items"]
    assert len(items) == 1 and items[0]["name_core"] == name


def test_comma_slot_list_keeps_all_slots():
    item = parse("Dolo 650 ek goli subah, dopahar, raat")["items"][0]
    assert {k for k, v in item["slots"].items() if v} == {"morning", "afternoon", "night"}


@pytest.mark.parametrize("text, core", [
    ("Take paracetamol 500 ek goli subah", "paracetamol"),
    ("mujhe Pan 40 ek goli subah", "Pan"),
    ("Pan 40 ek goli subah", "Pan"),
    ("please give mereko Pan 40 ek goli subah", "Pan"),
])
def test_leading_words_are_dropped_before_the_name(text, core):
    assert parse(text)["items"][0]["name_core"] == core


def test_leading_word_alone_is_kept_as_a_name():
    items = parse("Dena 650 ek goli subah")["items"]
    assert items[0]["name_core"] == "Dena"
