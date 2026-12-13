"""Guided questions after a dictated prescription: the live phone conversation replayed through the real turn code."""
import pytest

from app import sentences
from app.agent import dictation_ai, rules, rx_questions
from app.domain import schedule
from app.matching import load_drugs
from tests.conftest import REPO_ROOT, make_item
from tests.llm_support import client_script
from tests.turn_support import Rig

RX = "prescription record karna hai"
OPENING = ("Hello, I have a prescription with 2 medicines, one is Pan 40 to take before food, and one is "
           "Paracetamol Dolo 650 to take after food, and it is 2 times a day")
DRUGS = load_drugs(REPO_ROOT / "app" / "data" / "drugs.csv")


def med(name, **kw):
    return {"name": name, "strength": None, "amount": None, "unit": None, "slots": [], "food": None,
            "duration_days": None, "notes": None, "times_per_day": None, **kw}


def said(*meds):
    return {"english": "x", "medicines": list(meds)}


def texts(result):
    return [line["text"] for line in result["lines"]]


def pending_kind(rig):
    row = rig.store.pending_get(rig.pid, rig.clock.now())
    return row["kind"] if row else None


def keyless_to_questions(tmp_path, dictation="Pan 40 before food. Dolo 650 after food"):
    rig = Rig(tmp_path)
    rig.turn(RX)
    rig.turn(dictation)
    return rig, rig.turn("no")


# ------------------------------------------------------------ the live conversation

def test_live_conversation_with_the_model_asks_each_gap_then_saves_and_asks_for_stock(tmp_path):
    # The model puts "2 times a day" on Dolo only, as it did on the phone.
    client, seen = client_script(
        said(med("Pan", strength="40", food="before"),
             med("Paracetamol Dolo", strength="650", food="after", times_per_day=2)),
        said(med("Pan", strength="40", food="before", amount=1, unit="tablet"),
             med("Dolo", strength="650", food="after", slots=["morning", "night"])),
        said(med("Pan", strength="40", food="before", amount=1, unit="tablet", times_per_day=2),
             med("Dolo", strength="650", food="after", slots=["morning", "night"])),
        said(med("Pan", strength="40", food="before", amount=1, unit="tablet", slots=["morning", "night"],
                 duration_days=5),
             med("Dolo", strength="650", food="after", slots=["morning", "night"], duration_days=5)),
        said(med("Pan", strength="40", food="before", amount=1, unit="tablet", slots=["morning", "night"],
                 duration_days=5),
             med("Dolo", strength="650", food="after", amount=1, unit="tablet", slots=["morning", "night"],
                 duration_days=5)))
    rig = Rig(tmp_path, openrouter_api_key="k")
    rig.ctx.llm_client = client
    assert rig.ids(rig.turn(OPENING)) == ["regimen.take_photo"]

    result = rig.turn("No.")
    assert texts(result) == ["How much Pan 40 each time? For example one tablet."]
    assert pending_kind(rig) == "rx_missing" and result["action"]["type"] == "confirm"

    result = rig.turn("One tablet.")
    assert texts(result) == ["When do you take Pan 40? Morning, afternoon, evening, night, or how many times a day?"]
    assert "Pan 40" in seen[1]["messages"][-1]["content"] and "question_asked" in seen[1]["messages"][-1]["content"]

    assert texts(rig.turn("Twice a day.")) == ["For how many days do you take Pan 40? Or say keep going."]
    assert texts(rig.turn("5 days for both.")) == ["How much Dolo 650 each time? For example one tablet."]

    result = rig.turn("One tablet.")
    assert rig.ids(result) == ["regimen.readback", "regimen.readback", "regimen.confirm_prompt"]
    assert texts(result) == [
        "Medicine number one: Pan 40. One tablet, in the morning and at night. Before food. For 5 days.",
        "Medicine number two: Dolo 650. One tablet, in the morning and at night. After food. For 5 days.",
        "Shall I save these medicines? Say yes or no."]
    assert rig.store.list_medicines(rig.pid) == []

    assert rig.ids(rig.turn("Save karie")) == ["regimen.saved", "stock.ask_home"]
    saved = rig.store.list_medicines(rig.pid)
    assert [m["schedulable"] for m in saved] == [True, True]
    assert [m["item"]["unit"] for m in saved] == ["tablet", "tablet"]


def test_live_conversation_without_a_key_reads_plain_answers_by_rules(tmp_path):
    rig, result = keyless_to_questions(tmp_path)
    assert texts(result) == ["How much Pan 40 each time? For example one tablet."]
    assert texts(rig.turn("one tablet, twice a day for 5 days"))[0].startswith("How much Dolo 650")
    result = rig.turn("1 tablet, morning and night, 5 days")
    assert texts(result)[0].startswith("Medicine number one: Pan 40. One tablet, in the morning and at night.")
    assert texts(result)[1].startswith("Medicine number two: Dolo 650. One tablet, in the morning and at night.")
    assert rig.ids(rig.turn("Save karie")) == ["regimen.saved", "stock.ask_home"]
    assert all(m["schedulable"] for m in rig.store.list_medicines(rig.pid))


# ------------------------------------------------------------ names

def test_paracetamol_dolo_650_matches_the_brand_dolo_with_strength_650():
    client, _ = client_script(said(med("Paracetamol Dolo 650", amount=1)))
    item = dictation_ai.read(__import__("tests.llm_support", fromlist=["settings"]).settings(), "x", DRUGS,
                             client=client)[0]
    assert (item["name_matched"], item["strength"], item["generic"]) == ("Dolo", "650", "Paracetamol")
    assert item["unit"] == "tablet" and "name_unmatched" not in item["flags"]
    assert sentences.display_name(item) == "Dolo 650"


def test_two_different_brands_in_one_name_stay_ambiguous_and_are_asked(tmp_path):
    pan_dolo = said(med("Pan Dolo", strength="650", food="after"))
    client, _ = client_script(pan_dolo, pan_dolo, said(med("Dolo", strength="650", food="after")))
    rig = Rig(tmp_path, openrouter_api_key="k")
    rig.ctx.llm_client = client
    assert rig.ids(rig.turn(OPENING)) == ["regimen.speak_now"]
    rig.turn("Pan Dolo 650 after food")
    result = rig.turn("no")
    assert rig.ids(result) == ["rx.ask_name_options"] and texts(result) == ["Is it Pan or Dolo?"]
    assert texts(rig.turn("Dolo")) == ["How much Dolo 650 each time? For example one tablet."]


@pytest.mark.parametrize("item,shown", [
    ({"name_heard": "Pan", "strength": "40"}, "Pan 40"),
    ({"name_heard": "Pan 40", "strength": "40"}, "Pan 40"),
    ({"name_heard": "Dolo", "strength": "650 mg"}, "Dolo 650 mg"),
    ({"name_heard": "Dolo 650", "strength": "650 mg"}, "Dolo 650"),
    ({"name_heard": "Pan", "strength": None}, "Pan"),
    ({"name_matched": "Dolo", "strength": "650"}, "Dolo 650")])
def test_the_name_renderer_says_the_strength_once(item, shown):
    assert sentences.display_name(make_item(**item)) == shown


# ------------------------------------------------------------ skipping and asking once

def test_skipping_every_question_asks_each_once_then_says_what_is_missing_and_saves_unscheduled(tmp_path):
    rig, result = keyless_to_questions(tmp_path, "Pan 40 before food")
    asked = [rig.ids(result)[0]]
    for _ in range(2):
        result = rig.turn("I don't know")
        asked.append(rig.ids(result)[0])
    assert asked == ["rx.ask_amount", "rx.ask_times", "rx.ask_days"]
    result = rig.turn("skip")
    assert rig.ids(result) == ["regimen.readback", "regimen.still_missing", "regimen.confirm_prompt"]
    assert texts(result)[1] == "For Pan 40 I still need how much to take and when to take it, so no reminder yet."
    assert not any("ask your doctor" in t for t in texts(result))
    assert rig.ids(rig.turn("yes")) == ["regimen.saved", "stock.not_counted"]
    assert not rig.store.list_medicines(rig.pid)[0]["schedulable"]


def test_a_field_filled_by_one_answer_is_not_asked_again_and_an_unclear_answer_moves_on(tmp_path):
    rig, _ = keyless_to_questions(tmp_path, "Pan 40 before food")
    result = rig.turn("one tablet, morning and night, for 7 days")
    assert rig.ids(result)[0] == "regimen.readback"
    rig, _ = keyless_to_questions(tmp_path / "b", "Pan 40 before food")
    assert rig.ids(rig.turn("hmm okay")) == ["rx.ask_times"]


def test_a_bare_number_for_a_tablet_drug_sets_the_unit_so_stock_is_asked(tmp_path):
    rig, _ = keyless_to_questions(tmp_path, "Pan 40 before food")
    rig.turn("1")
    rig.turn("morning")
    result = rig.turn("5")
    assert rig.ids(result)[-1] == "regimen.confirm_prompt"
    assert rig.ids(rig.turn("save")) == ["regimen.saved", "stock.ask_home"]


# ------------------------------------------------------------ the lock still holds

def test_cancel_in_the_middle_of_the_questions_saves_nothing(tmp_path):
    rig, _ = keyless_to_questions(tmp_path)
    assert rig.ids(rig.turn("cancel")) == ["regimen.cancelled"]
    assert pending_kind(rig) is None and rig.store.list_medicines(rig.pid) == []


def test_urgent_words_go_out_and_the_same_question_is_asked_again(tmp_path):
    rig, _ = keyless_to_questions(tmp_path)
    assert rig.ids(rig.turn("I feel sick")) == ["notify.urgent_sent", "rx.ask_amount"]
    assert pending_kind(rig) == "rx_missing"
    assert [a["kind"] for a in rig.store.list_alerts(rig.pid)] == ["unwell"]


def test_a_question_in_the_middle_is_held_and_the_question_is_asked_again(tmp_path):
    rig, _ = keyless_to_questions(tmp_path)
    assert rig.ids(rig.turn("which medicine now")) == ["flow.hold", "rx.ask_amount"]


# ------------------------------------------------------------ save words

@pytest.mark.parametrize("text", ["save", "Save it", "save karo", "save kariye", "save kar do", "सेव करो",
                                  "सेव कर दो", "সেভ করো"])
def test_save_words_are_yes_only_where_the_app_asks_to_save(text):
    assert rules.yes_no(text, "hi", save=True) == "yes" and rules.bare_answer(text, "hi", save=True)
    assert rules.yes_no(text, "hi") == "unclear"


def test_theek_hai_save_karo_is_a_yes_when_saving(tmp_path):
    assert rules.yes_no("theek hai save karo", "hi", save=True) == "yes"
    assert rules.yes_no("ठीक है सेव करो", "hi", save=True) == "yes"


def test_save_does_not_answer_a_dose_question(tmp_path):
    rig = Rig(tmp_path)
    rig.seed()
    assert rig.ids(rig.turn("I took my medicine")) == ["dose.confirm_prompt"]
    assert rig.ids(rig.turn("save it")) != ["dose.logged"] and rig.statuses() == ["pending"]


def test_an_answer_only_fills_gaps_and_a_stock_sized_number_is_not_a_dose():
    from app.ocr import fusion
    drugs = DRUGS
    base = {"strength": None, "unit": None, "food": None, "notes": None}
    pan = fusion._photo_item(1, {**base, "name": "Pan", "strength": "40", "amount": 1, "unit": "tablet",
                                 "slots": ["morning", "night"], "duration_days": 5}, drugs)
    dolo = fusion._photo_item(2, {**base, "name": "Dolo", "strength": "650", "amount": None, "slots": [],
                                  "duration_days": None}, drugs)
    said = [fusion._photo_item(1, {**base, "name": "Pan", "strength": "40", "amount": 2, "unit": "tablet",
                                   "slots": ["morning"], "duration_days": 5}, drugs),
            fusion._photo_item(2, {**base, "name": "Dolo", "strength": "650", "amount": 15, "unit": "tablet",
                                   "slots": ["morning", "night"], "duration_days": 5}, drugs)]
    out = rx_questions.fill_gaps([pan, dolo], said)
    assert out[0]["amount"] == 1 and out[0]["slots"]["night"] is True
    assert out[1]["amount"] is None and out[1]["duration_days"] == 5 and out[1]["slots"]["night"] is True
