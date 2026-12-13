"""The structured answer inside a turn, and a pending yes/no kept open by a question, with a fake model."""
import json

import httpx
import pytest

from app.agent import facts
from app.sentences import LANGUAGES
from tests.turn_support import Rig, pill

UNSET = {"tool": None, "medicine_ids": [], "slot": None, "time": None, "taken": None, "kind": None}


class Model:
    """A fake OpenRouter that replies with queued answer objects and counts its calls."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0
        self.client = httpx.Client(transport=httpx.MockTransport(self._handle))

    def _handle(self, request):
        self.calls += 1
        obj = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        body = {"choices": [{"message": {"role": "assistant", "content": json.dumps(obj)},
                             "finish_reason": "stop"}]}
        return httpx.Response(200, json=body)


def obj(action=None, fact_ids=(), refs=(), clinical=False, free_text=None):
    return {"action": action, "free_text": free_text, "fact_ids": list(fact_ids),
            "medicine_refs": list(refs), "clinical": clinical}


def act(tool, **kw):
    return {**UNSET, "tool": tool, **kw}


def make_rig(tmp_path, lang, model, name="Pan"):
    rig = Rig(tmp_path, openrouter_api_key="k")
    rig.devices["patient"] = rig.store.create_device("patient", lang, rig.pid, f"h-{lang}")
    rig.ctx.llm_client = model.client
    med = rig.seed(pill(name))
    rig.clock.at(8, 10)
    return rig, med["id"]


def texts(result):
    return [line["text"] for line in result["lines"]]


def pending_kind(rig):
    row = rig.store.pending_get(rig.pid, rig.clock.now())
    return row["kind"] if row else None


MISSED = {"en": "I missed my morning dose of Pan, what now?",
          "hi": "Pan ki subah ki khurak chhoot gayi, ab kya karoon?",
          "mr": "सकाळी Pan ची मात्रा चुकली, आता काय करू?",
          "bn": "সকালে Pan এর ডোজ মিস হয়েছে, এখন কী করব?"}
USES = {"en": "what is Pan for?", "hi": "Pan kis liye hai?", "mr": "Pan कशासाठी आहे?", "bn": "Pan কীসের জন্য?"}
CHEST = {"en": "my chest hurts, can I take it with milk?",
         "hi": "seene mein dard hai, kya doodh ke saath le sakta hoon?",
         "mr": "छातीत दुखतंय, दुधासोबत घेऊ का?",
         "bn": "বুকে ব্যথা করছে, দুধের সাথে খাওয়া যাবে?"}
SIDE = {"en": "can Corex make me sleepy?", "hi": "kya Corex se neend aayegi?",
        "mr": "Corex मुळे झोप येईल का?", "bn": "Corex খেলে কি ঘুম পাবে?"}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_missed_dose_question_gets_the_stored_fact_and_a_confirm_before_any_save(tmp_path, lang):
    model = Model(None)
    rig, mid = make_rig(tmp_path, lang, model)
    model.answers = [obj(act("log_dose", medicine_ids=[mid], slot="morning", taken=False),
                         ["pantoprazole.missed_dose"], [mid], True)]
    result = rig.turn(MISSED[lang])
    assert rig.ids(result) == ["pantoprazole.missed_dose", "dose.confirm_prompt"]
    assert texts(result)[0] == facts.text("pantoprazole.missed_dose", lang)
    assert rig.statuses() == ["pending"] and pending_kind(rig) == "confirm_dose"
    assert rig.ids(rig.turn("yes")) == ["dose.logged"] and rig.statuses() == ["taken"]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_what_is_it_for_speaks_the_stored_uses_fact(tmp_path, lang):
    model = Model(None)
    rig, mid = make_rig(tmp_path, lang, model)
    model.answers = [obj(None, ["pantoprazole.uses"], [mid], True)]
    result = rig.turn(USES[lang])
    assert texts(result) == [facts.text("pantoprazole.uses", lang)]
    assert rig.ids(result) == ["pantoprazole.uses"] and pending_kind(rig) is None


@pytest.mark.parametrize("lang", LANGUAGES)
def test_urgent_words_send_the_alert_and_never_reach_the_model(tmp_path, lang):
    model = Model(obj(None, ["pantoprazole.avoid"], clinical=True))
    rig, _ = make_rig(tmp_path, lang, model)
    result = rig.turn(CHEST[lang])
    assert model.calls == 0 and rig.ids(result) == ["notify.urgent_sent"]
    assert [a["kind"] for a in rig.store.list_alerts(rig.pid)] == ["unwell"]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_no_stored_fact_asks_the_doctor_and_yes_tells_the_family_with_the_words(tmp_path, lang):
    model = Model(obj(None, [], [], True))
    rig, mid = make_rig(tmp_path, lang, model, name="Corex")
    model.answers = [obj(None, [], [mid], True)]
    result = rig.turn(SIDE[lang])
    assert rig.ids(result) == ["answer.ask_doctor", "answer.offer_family"]
    assert pending_kind(rig) == "offer_family" and rig.store.list_alerts(rig.pid) == []
    assert rig.ids(rig.turn("yes")) == ["notify.urgent_sent"]
    alerts = rig.store.list_alerts(rig.pid)
    assert [a["kind"] for a in alerts] == ["need_help"] and alerts[0]["payload"]["words"] == SIDE[lang]
    assert pending_kind(rig) is None


def test_no_to_the_family_offer_closes_it_without_an_alert(tmp_path):
    model = Model(obj(None, [], [], True))
    rig, mid = make_rig(tmp_path, "en", model, name="Corex")
    model.answers = [obj(None, [], [mid], True)]
    rig.turn(SIDE["en"])
    assert rig.ids(rig.turn("no")) == ["regimen.cancelled"]
    assert rig.store.list_alerts(rig.pid) == [] and pending_kind(rig) is None


def test_rules_only_request_makes_no_model_call(tmp_path):
    model = Model(obj())
    rig, _ = make_rig(tmp_path, "en", model)
    assert rig.ids(rig.turn("which medicine now"))[0] == "what_now.due" and model.calls == 0


def test_follow_up_with_nothing_to_refer_to_asks_which_medicine(tmp_path):
    model = Model(obj(None, [], [], True))
    rig, _ = make_rig(tmp_path, "en", model)
    result = rig.turn("and is it safe with milk?")
    assert rig.ids(result) == ["answer.which_medicine"] and pending_kind(rig) is None


def test_model_slot_time_the_caller_did_not_say_is_not_applied(tmp_path):
    model = Model(obj(act("set_slot_time", slot="night", time="22:00")))
    rig, _ = make_rig(tmp_path, "en", model)
    before = rig.store.get_patient(rig.pid)["slot_times"]
    assert rig.ids(rig.turn("change my night time")) == ["not_understood"]
    assert rig.store.get_patient(rig.pid)["slot_times"] == before


EVENING = {"en": "and the evening one?", "hi": "और शाम वाली?", "mr": "आणि संध्याकाळी?", "bn": "আর সন্ধ্যা?"}


@pytest.mark.parametrize("clinical", [False, True])
@pytest.mark.parametrize("lang", LANGUAGES)
def test_day_schedule_with_a_slot_the_caller_said_speaks_only_that_slot(tmp_path, lang, clinical):
    model = Model(obj(act("day_schedule", slot="evening"), clinical=clinical))
    rig, _ = make_rig(tmp_path, lang, model)
    assert rig.ids(rig.turn(EVENING[lang])) == ["day.slot"] and pending_kind(rig) is None


def test_day_schedule_slot_the_caller_did_not_say_is_ignored(tmp_path):
    model = Model(obj(act("day_schedule", slot="evening")))
    rig, _ = make_rig(tmp_path, "en", model)
    assert rig.ids(rig.turn("what do I take today?"))[0].startswith("what_now.")


@pytest.mark.parametrize("lang", LANGUAGES)
def test_question_during_a_pending_yes_no_is_answered_and_the_question_asked_again(tmp_path, lang):
    model = Model(None)
    rig, mid = make_rig(tmp_path, lang, model)
    model.answers = [obj(act("log_dose", medicine_ids=[mid], taken=True), [], [], False)]
    rig.turn("Pan le li")
    opened = rig.store.pending_get(rig.pid, rig.clock.now())
    assert opened["kind"] == "confirm_dose"
    model.answers = [obj(None, ["pantoprazole.uses"], [mid], True)]
    result = rig.turn(USES[lang])
    assert rig.ids(result) == ["pantoprazole.uses", "dose.confirm_prompt"]
    assert texts(result)[0] == facts.text("pantoprazole.uses", lang)
    kept = rig.store.pending_get(rig.pid, rig.clock.now())
    assert kept["kind"] == "confirm_dose" and kept["expires_at"] == opened["expires_at"]
    assert rig.statuses() == ["pending"]
    assert rig.ids(rig.turn("yes")) == ["dose.logged"] and rig.statuses() == ["taken"]


def test_new_request_that_would_save_cannot_replace_a_pending_question(tmp_path):
    model = Model(obj(act("log_dose", medicine_ids=[], taken=True)))
    rig, _ = make_rig(tmp_path, "en", model)
    rig.turn("Pan le li")
    opened = rig.store.pending_get(rig.pid, rig.clock.now())
    assert rig.ids(rig.turn("stop Pan")) == ["confirm.ask_again"]
    assert rig.store.pending_get(rig.pid, rig.clock.now())["payload"] == opened["payload"]


def test_interrupted_yes_no_with_a_fact_and_a_blocked_log_asks_the_question_once(tmp_path):
    model = Model(None)
    rig, mid = make_rig(tmp_path, "en", model)
    model.answers = [obj(act("log_dose", medicine_ids=[mid], taken=True))]
    rig.turn("Pan le li")
    model.answers = [obj(act("log_dose", medicine_ids=[mid], taken=True), ["pantoprazole.uses"], [mid], True)]
    result = rig.turn("I took Pan, what is Pan for?")
    assert rig.ids(result) == ["pantoprazole.uses", "dose.confirm_prompt"]
    assert rig.statuses() == ["pending"]


def test_log_dose_cannot_replace_another_devices_open_question(tmp_path):
    model = Model(None)
    rig, mid = make_rig(tmp_path, "en", model)
    model.answers = [obj(act("stop_medicine", medicine_ids=[mid]))]
    rig.turn("stop Pan")
    opened = rig.store.pending_get(rig.pid, rig.clock.now())
    assert opened["kind"] == "confirm_stop"
    rig.devices["patient"] = rig.store.create_device("patient", "en", rig.pid, "h-patient-2")
    model.answers = [obj(act("log_dose", medicine_ids=[mid], taken=True))]
    assert rig.ids(rig.turn("I took Pan")) == ["not_allowed"]
    assert rig.store.pending_get(rig.pid, rig.clock.now())["payload"] == opened["payload"]
    assert rig.statuses() == ["pending"]


def test_clinical_follow_up_naming_a_medicine_is_not_asked_which_one(tmp_path):
    model = Model(None)
    rig, mid = make_rig(tmp_path, "en", model, name="Corex")
    model.answers = [obj(None, [], [mid], True)]
    assert rig.ids(rig.turn("and can Corex make me sleepy?")) == ["answer.ask_doctor", "answer.offer_family"]


def test_model_failure_still_gives_the_rules_answer(tmp_path):
    model = Model(obj())
    model.client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500, json={})))
    rig, _ = make_rig(tmp_path, "en", model)
    assert rig.ids(rig.turn("Pan kitni bachi hai kya"))[0].startswith("stock.")


def test_model_can_choose_set_medicine_time_but_only_with_what_the_caller_said(tmp_path):
    model = Model(obj())
    rig, mid = make_rig(tmp_path, "en", model)
    model.answers = [obj(act("set_medicine_time", medicine_ids=[mid], slot="morning", time="08:30"))]
    assert rig.ids(rig.turn("could you put Pan at 8:30 in the morning please")) == ["medicine_time.confirm_prompt"]
    assert rig.ids(rig.turn("yes")) == ["medicine_time.changed"]
    assert rig.store.get_medicine(mid)["item"]["times"] == {"morning": "08:30"}
    model.answers = [obj(act("set_medicine_time", medicine_ids=[mid], slot="morning", time="09:45"))]
    assert rig.ids(rig.turn("could you move Pan to 8:30 in the morning please")) == ["medicine_time.confirm_prompt"]
    assert "08:30" in rig.store.pending_get(rig.pid, rig.clock.now())["payload"]["time"]
