"""Prescription and pack flows through the real turn code, fusion and the fixture OCR reader."""
import pytest

from app import ocr
from app.ocr import OcrFailed, fusion
from tests.turn_support import Rig, pill

RX = "prescription record karna hai"
DICTATION = "Pan 40 one tablet morning before food for 5 days"
PHOTO = b"FIXTURE:prescription_two_meds\n"
CONFLICT_PHOTO = b"FIXTURE:prescription_conflict\n"


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


def medicines(rig):
    return rig.store.list_medicines(rig.pid)


def skip_questions(rig, result):
    """Say skip to every guided question until the read-back comes."""
    while result["action"]["type"] == "confirm" and rig.store.pending_get(rig.pid, rig.clock.now())["kind"] == "rx_missing":
        result = rig.turn("skip")
    return result


def to_readback(rig, photo=PHOTO):
    assert rig.ids(rig.turn(RX)) == ["regimen.speak_now"]
    result = rig.turn(DICTATION, audio=b"RIFFxxxx")
    assert rig.ids(result) == ["regimen.take_photo"]
    assert result["action"]["type"] == "ask_photo" and result["action"]["camera_kind"] == "prescription"
    return skip_questions(rig, rig.turn(None, event="image", image=photo, mime="image/jpeg"))


def test_yes_to_having_a_photo_opens_the_camera_and_no_saves_from_voice(rig):
    rig.turn(RX)
    rig.turn(DICTATION)
    result = rig.turn("haan")
    assert rig.ids(result) == ["regimen.opening_camera"] and result["action"]["type"] == "open_camera"
    assert "regimen.confirm_prompt" in rig.ids(rig.turn("nahi"))


def test_full_prescription_saves_only_after_yes(rig):
    result = to_readback(rig)
    assert "regimen.confirm_prompt" in rig.ids(result) and "regimen.photo_only" in rig.ids(result)
    assert result["debug"]["ocr"] == "fixture" and medicines(rig) == []
    assert rig.ids(rig.turn("haan")) == ["regimen.saved", "stock.ask_home"]
    saved = medicines(rig)
    assert len(saved) == 2 and all(m["schedulable"] for m in saved)
    assert {m["source"] for m in saved} == {"both", "photo"}
    assert rig.store.stock_get(saved[0]["id"]) == 0


def test_dictation_audio_is_kept_as_a_recording(rig, tmp_path):
    to_readback(rig)
    assert list((tmp_path / "recordings" / rig.pid).glob("*.wav"))


def test_skip_photo_reads_back_voice_only(rig):
    rig.turn(RX)
    rig.turn(DICTATION)
    result = rig.turn("skip")
    assert result["debug"]["ocr"] is None
    assert "regimen.photo_only" not in rig.ids(result) and rig.ids(result)[-1] == "regimen.confirm_prompt"
    rig.turn("yes")
    assert [m["source"] for m in medicines(rig)] == ["voice"]


def test_missing_duration_is_saved_ongoing_with_a_note(rig):
    rig.turn(RX)
    rig.turn("Pan 40 one tablet in the morning before food")
    assert rig.ids(rig.turn("skip")) == ["rx.ask_days"]
    result = rig.turn("skip")
    assert "rx.duration_not_said" in rig.ids(result)
    rig.turn("haan")
    assert medicines(rig)[0]["end_date"] is None


def test_conflicting_photo_is_flagged_and_not_scheduled(rig):
    result = to_readback(rig, CONFLICT_PHOTO)
    assert "regimen.conflict" in rig.ids(result)
    rig.turn("haan")
    pan = [m for m in medicines(rig) if m["item"].get("conflicts")]
    assert pan and not pan[0]["schedulable"]


def test_conflicted_days_is_not_also_reported_as_not_said(rig):
    rig.turn(RX)
    rig.turn("Pan 40 one tablet morning for 10 days", audio=b"RIFFxxxx")
    result = rig.turn(None, event="image", image=PHOTO, mime="image/jpeg")
    texts = [line["text"] for line in result["lines"]]
    assert "days: you said 10, the photo says 5." in texts
    assert "rx.duration_not_said" not in rig.ids(result)


def test_readback_numbers_medicines_continuously(rig):
    rig.turn(RX)
    rig.turn("Pan 40 one tablet morning for 10 days", audio=b"RIFFxxxx")
    result = skip_questions(rig, rig.turn(None, event="image", image=PHOTO, mime="image/jpeg"))
    numbered = [t["text"] for t in result["lines"] if t["text"].startswith("Medicine number")]
    assert [t.split(".")[0] for t in numbered] == ["Medicine number one: Pan 40", "Medicine number two: Calpol 500 mg"]


def test_conflicting_food_reads_in_lower_case_mid_sentence(rig):
    rig.turn(RX)
    rig.turn("Pan 40 one tablet morning after food for 5 days", audio=b"RIFFxxxx")
    result = rig.turn(None, event="image", image=PHOTO, mime="image/jpeg")
    assert "food: you said after food, the photo says before food." in [t["text"] for t in result["lines"]]


def test_cancel_at_readback_saves_nothing(rig):
    to_readback(rig)
    assert rig.ids(rig.turn("cancel")) == ["regimen.cancelled"]
    assert medicines(rig) == []


def test_saving_after_the_slot_passed_creates_no_dose_for_it(rig):
    rig.clock.at(10, 0)
    rig.turn(RX)
    rig.turn(DICTATION)
    rig.turn("skip")
    rig.turn("haan")
    assert rig.store.ensure_doses(rig.pid, rig.clock.now().date()) == []


def test_pack_with_count_sets_stock_after_yes_only(rig):
    med = rig.seed(pill("Pan"), stock=2)
    result = rig.turn("stock add karna hai")
    assert rig.ids(result) == ["stock.ask_add"] and result["action"]["type"] == "ask_stock"
    assert result["action"]["camera_kind"] == "pack"
    result = rig.turn(None, event="image", image=b"FIXTURE:pack_pan_30\n")
    assert rig.ids(result) == ["stock.readback_add_line", "stock.confirm_prompt"]
    assert rig.store.stock_get(med["id"]) == 2
    assert rig.ids(rig.turn("haan")) == ["stock.saved"]
    assert rig.store.stock_get(med["id"]) == 32
    assert [e["delta"] for e in rig.store.stock_events(med["id"])][-1] == 30


def test_pack_without_count_asks_then_reads_the_number(rig):
    med = rig.seed(pill("Crocin"), stock=0)
    rig.turn("stock add karna hai")
    assert rig.ids(rig.turn(None, event="image", image=b"FIXTURE:pack_no_count\n")) == ["stock.ask_strip_size"]
    assert rig.ids(rig.turn("tees")) == ["stock.readback_add_line", "stock.confirm_prompt"]
    rig.turn("haan")
    assert rig.store.stock_get(med["id"]) == 30


def test_pack_matching_two_medicines_is_not_matched(rig):
    rig.seed(pill("Pan"))
    rig.seed(pill("Pan", slots=("night",)))
    rig.turn("stock add karna hai")
    result = rig.turn(None, event="image", image=b"FIXTURE:pack_pan_30\n")
    assert rig.ids(result) == ["stock.no_match"]


def test_ocr_failure_keeps_the_pending_action(rig):
    rig.seed(pill("Pan"))
    rig.turn("stock add karna hai")
    result = rig.turn(None, event="image", image=b"FIXTURE:missing\n")
    assert rig.ids(result) == ["ocr.failed"] and result["action"]["camera_kind"] == "pack"
    assert rig.ids(rig.turn(None, event="image", image=b"FIXTURE:pack_pan_30\n")) == [
        "stock.readback_add_line", "stock.confirm_prompt"]


def test_provider_error_in_a_prescription_photo_keeps_pending(rig):
    def broken(kind, image, mime):
        raise OcrFailed("ocr_provider_error", "down")
    rig.ctx.reader = broken
    result = to_readback(rig)
    assert rig.ids(result) == ["ocr.failed"] and result["action"]["camera_kind"] == "prescription"


def test_demo_default_reads_an_unknown_photo_as_the_sample_prescription(tmp_path):
    rig = Rig(tmp_path, ocr_fixture_default=True)
    result = to_readback(rig, b"not a fixture photo")
    assert "regimen.confirm_prompt" in rig.ids(result) and "Telma" in str(result)


def test_unknown_photo_without_demo_default_is_could_not_read(rig):
    result = to_readback(rig, b"not a fixture photo")
    assert rig.ids(result) == ["ocr.failed"]


def test_unreadable_photo_result_keeps_the_dictation_pending(rig, monkeypatch):
    def broken_fuse(voice_items, medicines, drugs):
        raise RuntimeError("fusion failed")
    monkeypatch.setattr(fusion, "fuse", broken_fuse)
    result = to_readback(rig)
    assert result["action"]["camera_kind"] == "prescription" and "regimen.readback" not in rig.ids(result)
    monkeypatch.undo()
    result = rig.turn(None, event="image", image=PHOTO, mime="image/jpeg")
    assert "regimen.confirm_prompt" in rig.ids(result)


def test_photo_with_only_a_blank_name_reads_back_the_dictated_medicine(rig):
    blank = {"medicines": [{"name": "", "strength": None, "amount": 1, "unit": "tablet", "slots": ["night"],
                            "food": None, "duration_days": 3, "notes": None}]}
    rig.ctx.reader = lambda kind, image, mime: blank
    rig.turn(RX)
    rig.turn("Pan 40 ek goli subah khane se pehle 5 din", audio=b"RIFFxxxx")
    result = rig.turn(None, event="image", image=PHOTO, mime="image/jpeg")
    assert "regimen.confirm_prompt" in rig.ids(result)
    assert rig.ids(result).count("regimen.readback") == 1


def test_pack_with_a_different_strength_is_not_matched(rig):
    rig.seed(pill("Pan", strength="20 mg"))
    rig.turn("stock add karna hai")
    assert rig.ids(rig.turn(None, event="image", image=b"FIXTURE:pack_pan_30\n")) == ["stock.no_match"]


def test_pack_strength_picks_the_right_one_of_two_pans(rig):
    rig.seed(pill("Pan", strength="20 mg"))
    big = rig.seed(pill("Pan", strength="40 mg", slots=("night",)), stock=0)
    rig.turn("stock add karna hai")
    assert rig.ids(rig.turn(None, event="image", image=b"FIXTURE:pack_pan_30\n")) == ["stock.readback_add_line", "stock.confirm_prompt"]
    rig.turn("haan")
    assert rig.store.stock_get(big["id"]) == 30


# ---------------------------------------------------------------- spoken corrections at the confirm step

def dictated(**kw):
    return {"name": "Pan", "strength": "40", "amount": 1, "unit": "tablet", "slots": ["morning"], "food": "before",
            "duration_days": 5, "notes": None, "times_per_day": None, **kw}


def fake_model(dictation, revision):
    """Answers the revise call (its user message carries the current list) or the dictation call."""
    import json
    import httpx

    def handler(request):
        user = json.loads(request.content)["messages"][-1]["content"]
        meds = revision if "current_medicines" in user else (dictation if "Pan" in user else [])
        body = {"english": "x", "medicines": meds}
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": json.dumps(body)},
                                                      "finish_reason": "stop"}]})
    return httpx.Client(transport=httpx.MockTransport(handler))


def to_confirm(tmp_path, revision):
    rig = Rig(tmp_path, openrouter_api_key="k")
    rig.ctx.llm_client = fake_model([dictated()], revision)
    rig.turn(RX)
    rig.turn("Pan 40 morning before food 5 days")
    assert "regimen.confirm_prompt" in rig.ids(rig.turn("skip"))
    return rig


def test_spoken_correction_at_confirm_is_applied_and_read_back_again(tmp_path):
    rig = to_confirm(tmp_path, [dictated(strength="80", duration_days=7)])
    result = rig.turn("Pan 80 hai aur saat din ke liye")
    assert rig.ids(result)[-1] == "regimen.confirm_prompt" and result["action"]["type"] == "confirm"
    assert "For 7 days." in result["lines"][0]["text"]
    assert medicines(rig) == []
    assert rig.ids(rig.turn("haan")) == ["regimen.saved", "stock.ask_home"]
    saved = medicines(rig)[0]
    assert saved["item"]["strength"] == "80" and saved["item"]["duration_days"] == 7
    assert saved["source"] == "voice"


def test_speech_that_changes_nothing_falls_through_to_ask_again(tmp_path):
    rig = to_confirm(tmp_path, [dictated()])
    assert rig.ids(rig.turn("hmm")) == ["confirm.ask_again"]
    assert medicines(rig) == []


def test_no_at_confirm_keeps_the_list_and_cancel_still_cancels(tmp_path):
    rig = to_confirm(tmp_path, [dictated()])
    result = rig.turn("nahi")
    assert rig.ids(result) == ["regimen.what_to_change"] and result["action"]["type"] == "confirm"
    assert rig.ids(rig.turn("cancel")) == ["regimen.cancelled"] and medicines(rig) == []
    rig = to_confirm(tmp_path / "b", [dictated()])
    rig.turn("no")
    assert rig.ids(rig.turn("yes")) == ["regimen.saved", "stock.ask_home"] and len(medicines(rig)) == 1


def test_no_or_yes_with_a_correction_applies_it_instead_of_asking_or_saving(tmp_path):
    rig = to_confirm(tmp_path, [dictated(strength="80")])
    result = rig.turn("nahi, Pan 80 hai")
    assert rig.ids(result)[-1] == "regimen.confirm_prompt" and "regimen.what_to_change" not in rig.ids(result)
    rig = to_confirm(tmp_path / "b", [dictated(strength="80")])
    assert rig.ids(rig.turn("haan, Pan 80 hai"))[-1] == "regimen.confirm_prompt" and medicines(rig) == []
    rig.turn("haan")
    assert medicines(rig)[0]["item"]["strength"] == "80"


def test_no_without_a_model_key_cancels_as_before(rig):
    rig.turn(RX)
    rig.turn(DICTATION)
    rig.turn("skip")
    assert rig.ids(rig.turn("nahi")) == ["regimen.cancelled"]


def test_correction_keeps_conflicts_photo_only_and_untouched_medicines(tmp_path):
    rig = Rig(tmp_path, openrouter_api_key="k")
    two = [dictated(), dictated(name="Dolo", strength="650", slots=["night"], food=None)]
    rig.ctx.llm_client = fake_model(two, [dictated(strength=None, food=None),
                                    dictated(name="Dolo", strength="500", slots=["night"], food=None)])
    rig.ctx.reader = ocr.get_reader()
    rig.turn(RX)
    rig.turn("Pan 40 morning after food 5 days")
    result = rig.turn(None, event="image", image=CONFLICT_PHOTO, mime="image/jpeg")
    assert "regimen.conflict" in rig.ids(result)
    result = rig.turn("Dolo 500 hai")
    assert "regimen.conflict" in rig.ids(result)
    rig.turn("haan")
    pan, dolo = sorted(medicines(rig), key=lambda m: m["item"]["name_core"] != "Pan")
    assert pan["item"]["conflicts"] and not pan["schedulable"]
    assert dolo["item"]["strength"] == "500" and dolo["item"]["provenance"]["strength"] == "voice"


def test_a_reply_that_drops_a_medicine_is_not_applied(tmp_path):
    rig = Rig(tmp_path, openrouter_api_key="k")
    rig.ctx.llm_client = fake_model([dictated(), dictated(name="Dolo", strength="650")],
                                    [dictated(strength="80")])
    rig.turn(RX)
    rig.turn("Pan 40 and Dolo 650")
    rig.turn("skip")
    assert rig.ids(rig.turn("Pan 80 hai")) == ["confirm.ask_again"]


def test_a_photo_that_fills_every_gap_goes_straight_to_the_save_question(rig):
    rig.turn(RX)
    rig.turn("Pan 40 aur Dolo 650")
    result = rig.turn(None, event="image", image=PHOTO, mime="image/jpeg")
    assert not [i for i in rig.ids(result) if i.startswith("rx.ask_")]
    assert rig.ids(result)[-1] == "regimen.confirm_prompt"
