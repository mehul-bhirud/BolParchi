"""Prescription and pack flows through the real turn code, fusion and the fixture OCR reader."""
import pytest

from app.ocr import OcrFailed, fusion
from tests.turn_support import Rig, pill

RX = "prescription record karna hai"
DICTATION = "Pan 40 one tablet morning for 5 days"
PHOTO = b"FIXTURE:prescription_two_meds\n"
CONFLICT_PHOTO = b"FIXTURE:prescription_conflict\n"


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


def medicines(rig):
    return rig.store.list_medicines(rig.pid)


def to_readback(rig, photo=PHOTO):
    assert rig.ids(rig.turn(RX)) == ["regimen.speak_now"]
    result = rig.turn(DICTATION, audio=b"RIFFxxxx")
    assert rig.ids(result) == ["regimen.take_photo"]
    assert result["action"]["type"] == "ask_photo" and result["action"]["camera_kind"] == "prescription"
    return rig.turn(None, event="image", image=photo, mime="image/jpeg")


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
    result = rig.turn(None, event="image", image=PHOTO, mime="image/jpeg")
    numbered = [t["text"] for t in result["lines"] if t["text"].startswith("Medicine number")]
    assert numbered == ["Medicine number one: Pan 40.", "Medicine number two: Calpol."]


def test_conflicting_food_reads_in_lower_case_mid_sentence(rig):
    rig.turn(RX)
    rig.turn("Pan 40 one tablet morning after food for 5 days", audio=b"RIFFxxxx")
    result = rig.turn(None, event="image", image=PHOTO, mime="image/jpeg")
    assert "food: you said after food, the photo says before food." in [t["text"] for t in result["lines"]]


def test_no_to_readback_saves_nothing(rig):
    to_readback(rig)
    assert rig.ids(rig.turn("nahi")) == ["regimen.cancelled"]
    assert medicines(rig) == []


def test_saving_after_the_slot_passed_creates_no_dose_for_it(rig):
    rig.clock.at(10, 0)
    rig.turn(RX)
    rig.turn(DICTATION)
    rig.turn("skip")
    rig.turn("haan")
    assert rig.store.ensure_doses(rig.pid, rig.clock.now().date()) == []


def test_pack_with_count_adds_stock_after_yes_only(rig):
    med = rig.seed(pill("Pan"), stock=2)
    result = rig.turn("stock add karna hai")
    assert rig.ids(result) == ["stock.ask_home"] and result["action"]["type"] == "ask_stock"
    assert result["action"]["camera_kind"] == "pack"
    result = rig.turn(None, event="image", image=b"FIXTURE:pack_pan_30\n")
    assert rig.ids(result) == ["stock.readback_line", "stock.confirm_prompt"]
    assert rig.store.stock_get(med["id"]) == 2
    assert rig.ids(rig.turn("haan")) == ["stock.saved"]
    assert rig.store.stock_get(med["id"]) == 32
    assert [e["delta"] for e in rig.store.stock_events(med["id"])][-1] == 30


def test_pack_without_count_asks_then_reads_the_number(rig):
    med = rig.seed(pill("Crocin"), stock=0)
    rig.turn("stock add karna hai")
    assert rig.ids(rig.turn(None, event="image", image=b"FIXTURE:pack_no_count\n")) == ["stock.ask_strip_size"]
    assert rig.ids(rig.turn("tees")) == ["stock.readback_line", "stock.confirm_prompt"]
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
        "stock.readback_line", "stock.confirm_prompt"]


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
    rig.turn("Pan 40 ek goli subah 5 din", audio=b"RIFFxxxx")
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
    assert rig.ids(rig.turn(None, event="image", image=b"FIXTURE:pack_pan_30\n")) == ["stock.readback_line", "stock.confirm_prompt"]
    rig.turn("haan")
    assert rig.store.stock_get(big["id"]) == 30
