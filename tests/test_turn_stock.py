"""The add-medicines flow lock and the stock step, through the real turn code with fake models."""
import json
from datetime import timedelta

import httpx
import pytest

from tests.turn_support import Rig, pill

RX = "prescription record karna hai"


class Model:
    """A fake OpenRouter: replies with one object (or fails) and records each request's schema name."""

    def __init__(self, obj=None, raises=None):
        self.obj, self.raises, self.names = obj, raises, []
        self.client = httpx.Client(transport=httpx.MockTransport(self._handle))

    def _handle(self, request):
        self.last = json.loads(request.content)
        self.names.append(self.last["response_format"]["json_schema"]["name"])
        if self.raises:
            raise self.raises
        body = {"choices": [{"message": {"role": "assistant", "content": json.dumps(self.obj)},
                             "finish_reason": "stop"}]}
        return httpx.Response(200, json=body)


def entry(med, count, unit=None, per=None):
    return {"medicine_id": med["id"], "count": count, "unit": unit, "units_per_strip": per}


def said(*entries, skip=False):
    return {"skip": skip, "medicines": list(entries)}


def open_flow(rig, kind, payload, ask):
    rig.store.pending_put(rig.pid, kind, {**payload, "device_id": rig.devices["patient"]["id"], "ask": ask},
                          rig.clock.now() + timedelta(seconds=900))


def open_stock(rig, *meds):
    open_flow(rig, "stock_entry", {"medicine_ids": [m["id"] for m in meds]}, [["stock.ask_home", {}]])


def pending_kind(rig):
    row = rig.store.pending_get(rig.pid, rig.clock.now())
    return row["kind"] if row else None


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


@pytest.fixture
def two(rig):
    return rig.seed(pill("Pan"), stock=0), rig.seed(pill("Dolo", slots=("night",)), stock=0)


def keyed(tmp_path, model):
    rig = Rig(tmp_path, openrouter_api_key="k")
    rig.ctx.llm_client = model.client
    return rig


# ------------------------------------------------------------ the lock

@pytest.mark.parametrize("kind,ask,asked", [
    ("confirm_regimen", [["regimen.confirm_prompt", {}]], "regimen.confirm_prompt"),
    ("stock_entry", [["stock.ask_home", {}]], "stock.ask_home"),
])
def test_a_question_inside_the_flow_is_held_and_never_reaches_the_answer_model(tmp_path, kind, ask, asked):
    model = Model(said())
    rig = keyed(tmp_path, model)
    med = rig.seed(pill("Pan"), stock=0)
    payload = {"items": [pill("Pan")]} if kind == "confirm_regimen" else {"medicine_ids": [med["id"]]}
    open_flow(rig, kind, payload, ask)
    result = rig.turn("what is Pan for?")
    assert rig.ids(result) == ["flow.hold", asked] and pending_kind(rig) == kind
    assert "answer" not in model.names


@pytest.mark.parametrize("kind,payload,ask,asked", [
    ("dictation", {}, [["regimen.speak_now", {}]], "regimen.speak_now"),
    ("confirm_regimen", {"items": [pill("Pan")]}, [["regimen.confirm_prompt", {}]], "regimen.confirm_prompt"),
    ("stock_entry", {"medicine_ids": []}, [["stock.ask_home", {}]], "stock.ask_home"),
])
def test_urgent_words_go_out_over_a_flow_step_and_the_step_is_asked_again(rig, kind, payload, ask, asked):
    open_flow(rig, kind, payload, ask)
    assert rig.ids(rig.turn("I feel sick")) == ["notify.urgent_sent", asked]
    assert [a["kind"] for a in rig.store.list_alerts(rig.pid)] == ["unwell"] and pending_kind(rig) == kind


def test_a_dictation_that_names_a_medicine_is_not_treated_as_urgent(rig):
    rig.turn(RX)
    result = rig.turn("Pan 40 one tablet morning for 5 days, I have fever")
    assert rig.ids(result) == ["regimen.take_photo"] and rig.store.list_alerts(rig.pid) == []


def test_cancel_leaves_the_flow(rig):
    open_flow(rig, "confirm_regimen", {"items": [pill("Pan")]}, [["regimen.confirm_prompt", {}]])
    assert rig.ids(rig.turn("cancel")) == ["regimen.cancelled"] and pending_kind(rig) is None


def test_a_flow_step_stays_open_for_fifteen_minutes(rig):
    rig.turn(RX)
    rig.clock.current += timedelta(minutes=14)
    assert rig.ids(rig.turn("Pan 40 one tablet morning for 5 days")) == ["regimen.take_photo"]


def test_a_request_during_dictation_is_held_but_a_dictated_medicine_is_kept(rig):
    rig.turn(RX)
    assert rig.ids(rig.turn("which medicine now")) == ["flow.hold", "regimen.speak_now"]
    assert pending_kind(rig) == "dictation"


# ------------------------------------------------------------ stock by voice

def test_add_stock_intent_opens_the_stock_step_for_every_counted_medicine(rig, two):
    # Ways patients say it, the medicine name in between included; a "how much is left" stays a status question.
    for said in ("मुझे Pan Fatti का stock डालना है।", "मेरे पास Pan 40 का stock है।"):
        assert rig.ids(rig.turn(said)) == ["stock.ask_add"], said
        rig.store.pending_clear(rig.pid)
    assert "stock.ask_home" not in rig.ids(rig.turn("Pan ka stock kitna bacha hai?"))
    result = rig.turn("stock add karna hai")
    assert rig.ids(result) == ["stock.ask_add"]
    assert result["action"]["type"] == "ask_stock" and result["action"]["camera_kind"] == "pack"
    assert set(rig.store.pending_get(rig.pid, rig.clock.now())["payload"]["medicine_ids"]) == {m["id"] for m in two}


def test_spoken_counts_for_two_medicines_are_read_back_and_saved_after_yes(tmp_path):
    pan_dolo = Model()
    rig = keyed(tmp_path, pan_dolo)
    pan, dolo = rig.seed(pill("Pan"), stock=0), rig.seed(pill("Dolo", slots=("night",)), stock=0)
    pan_dolo.obj = said(entry(pan, 30, "tablet"), entry(dolo, 20))
    open_stock(rig, pan, dolo)
    result = rig.turn("Pan 30 tablets and Dolo 20")
    assert rig.ids(result) == ["stock.readback_line", "stock.readback_line", "stock.confirm_prompt"]
    assert result["action"]["type"] == "confirm" and rig.store.stock_get(pan["id"]) == 0
    assert rig.ids(rig.turn("haan")) == ["stock.saved", "stock.saved"]
    assert (rig.store.stock_get(pan["id"]), rig.store.stock_get(dolo["id"])) == (30, 20)


def test_the_stock_model_is_asked_for_a_strict_schema_limited_to_the_open_medicines(tmp_path):
    model = Model(said())
    rig = keyed(tmp_path, model)
    pan = rig.seed(pill("Pan"), stock=0)
    open_stock(rig, pan)
    rig.turn("thirty")
    schema = model.last["response_format"]["json_schema"]
    item = schema["schema"]["properties"]["medicines"]["items"]["properties"]["medicine_id"]
    assert schema["strict"] is True and item["enum"] == [pan["id"]]
    assert model.last["provider"] == {"require_parameters": True} and model.last["reasoning"] == {"enabled": False}


def test_a_failed_model_falls_back_to_the_numbers_after_each_name(tmp_path):
    rig = keyed(tmp_path, Model(raises=httpx.ReadTimeout("slow")))
    pan, dolo = rig.seed(pill("Pan"), stock=0), rig.seed(pill("Dolo", slots=("night",)), stock=0)
    open_stock(rig, pan, dolo)
    assert rig.ids(rig.turn("Pan 30 Dolo 20"))[-1] == "stock.confirm_prompt"
    rig.turn("yes")
    assert (rig.store.stock_get(pan["id"]), rig.store.stock_get(dolo["id"])) == (30, 20)


@pytest.mark.parametrize("keyed_model", [True, False])
def test_strips_without_a_size_ask_the_size_and_never_guess(tmp_path, keyed_model):
    model = Model()
    rig = keyed(tmp_path, model) if keyed_model else Rig(tmp_path)
    pan = rig.seed(pill("Pan"), stock=0)
    model.obj = said(entry(pan, 2, "strip"))
    open_stock(rig, pan)
    assert rig.ids(rig.turn("2 strips of Pan" if keyed_model else "Pan 2 strips")) == ["stock.ask_strip_size"]
    assert pending_kind(rig) == "stock_units" and rig.store.stock_get(pan["id"]) == 0
    assert rig.ids(rig.turn("ten")) == ["stock.readback_line", "stock.confirm_prompt"]
    rig.turn("haan")
    assert rig.store.stock_get(pan["id"]) == 20


def test_strip_sizes_are_asked_one_medicine_at_a_time(tmp_path):
    model = Model()
    rig = keyed(tmp_path, model)
    pan, dolo = rig.seed(pill("Pan"), stock=0), rig.seed(pill("Dolo", slots=("night",)), stock=0)
    model.obj = said(entry(pan, 1, "strip"), entry(dolo, 3, "pack"))
    open_stock(rig, pan, dolo)
    assert rig.ids(rig.turn("a strip of Pan, 3 packs of Dolo")) == ["stock.ask_strip_size"]
    assert rig.ids(rig.turn("15")) == ["stock.ask_strip_size"]
    assert rig.ids(rig.turn("10"))[-1] == "stock.confirm_prompt"
    rig.turn("haan")
    assert (rig.store.stock_get(pan["id"]), rig.store.stock_get(dolo["id"])) == (15, 30)


@pytest.mark.parametrize("text,obj", [("skip", None), ("no idea", said(skip=True))])
def test_skip_or_not_knowing_ends_the_flow_without_stock(tmp_path, text, obj):
    rig = keyed(tmp_path, Model(obj))
    pan = rig.seed(pill("Pan"), stock=0)
    open_stock(rig, pan)
    assert rig.ids(rig.turn(text)) == ["stock.skipped"] and pending_kind(rig) is None
    assert rig.store.stock_events(pan["id"]) == []


def test_a_no_at_the_read_back_asks_again_what_they_have(rig):
    pan = rig.seed(pill("Pan"), stock=0)
    open_stock(rig, pan)
    rig.turn("30")
    assert rig.ids(rig.turn("nahi")) == ["stock.ask_home"] and pending_kind(rig) == "stock_entry"
    assert rig.store.stock_events(pan["id"]) == []


def test_a_question_with_a_number_is_held_not_read_as_a_count(rig):
    pan = rig.seed(pill("Pan"), stock=0)
    open_stock(rig, pan)
    assert rig.ids(rig.turn("what is the dose of Pan 40")) == ["flow.hold", "stock.ask_home"]
    assert pending_kind(rig) == "stock_entry"


def test_speech_with_no_count_says_what_was_missed_and_asks_again(rig):
    pan = rig.seed(pill("Pan"), stock=0)
    open_stock(rig, pan)
    assert rig.ids(rig.turn("hmm not sure")) == ["stock.not_caught", "stock.ask_home"]
    assert pending_kind(rig) == "stock_entry"


# ------------------------------------------------------------ stock by photos

def test_several_photos_in_one_turn_are_counted_per_medicine_with_expiry(tmp_path):
    from tests.api_support import Api
    from app.ocr import OcrFailed

    packs = {b"pan": {"brand": "Pan", "strength": None, "units_per_pack": 15, "expiry": "2027-03"},
             b"dolo": {"brand": "Dolo", "strength": None, "units_per_pack": 10, "expiry": None},
             b"other": {"brand": "Zzzq", "strength": None, "units_per_pack": 10, "expiry": None}}
    packs[b"pan2"] = packs[b"pan"]

    def reader(kind, image, mime):
        if image not in packs:
            raise OcrFailed("ocr_provider_error", "down")
        return packs[image]

    api = Api(tmp_path)
    api.register("patient")
    api.app.state.ctx.reader = reader
    pid = api.store.list_patients()[0]["id"]
    meds = {n: api.store.save_medicines(pid, [{"item": pill(n, slots=("morning",)), "schedulable": True,
                                               "source": "voice"}], api.clock.now().date())[0]
            for n in ("Pan", "Dolo")}
    assert api.turn("patient", "stock add karna hai").json()["action"]["type"] == "ask_stock"
    body = api.turn("patient", None, event="image", images=[b"pan", b"pan2", b"pan", b"dolo", b"other", b"broken"]).json()
    assert body["debug"]["reply_ids"] == ["stock.no_match", "ocr.failed", "stock.readback_add_line",
                                          "stock.readback_add_line", "stock.confirm_prompt"]
    assert any("2027-03" in line["text"] for line in body["lines"])
    assert body["action"]["type"] == "confirm"
    api.turn("patient", "yes")
    assert (api.store.stock_get(meds["Pan"]["id"]), api.store.stock_get(meds["Dolo"]["id"])) == (30, 10)


def test_asking_to_add_stock_adds_the_count_to_what_is_there(rig):
    pan = rig.seed(pill("Pan"), stock=10)
    assert rig.ids(rig.turn("stock add karna hai")) == ["stock.ask_add"]
    ids = rig.ids(rig.turn("Pan 25"))
    assert "stock.readback_add_line" in ids and "stock.confirm_prompt" in ids
    assert rig.ids(rig.turn("haan")) == ["stock.saved"]
    assert rig.store.stock_get(pan["id"]) == 35


def test_a_dictation_turn_that_also_routes_to_an_intent_asks_the_dictation_model_once(tmp_path):
    items = {"english": "Pan", "medicines": [{"name": "Pan", "strength": "40", "amount": 1, "unit": "tablet",
                                              "slots": ["morning"], "food": None, "duration_days": 5,
                                              "notes": None, "times_per_day": None}]}
    model = Model(items)
    rig = keyed(tmp_path, model)
    open_flow(rig, "dictation", {}, [["regimen.speak_now", {}]])
    rig.turn("Pan 40 one tablet morning for 5 days, which medicine now")
    assert len(model.names) == 1


def test_counting_what_is_at_home_after_a_prescription_sets_the_stock(rig):
    pan = rig.seed(pill("Pan"), stock=10)
    open_flow(rig, "stock_entry", {"medicine_ids": [pan["id"]]}, [["stock.ask_home", {}]])
    assert "stock.readback_line" in rig.ids(rig.turn("Pan 25"))
    rig.turn("haan")
    assert rig.store.stock_get(pan["id"]) == 25
