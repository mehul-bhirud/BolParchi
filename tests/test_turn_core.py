"""Turn core: pending answers, dose handlers and the retro question, through the real turn code."""
import re
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from app.agent.turn import handle_turn
from tests.api_support import FakePush
from tests.turn_support import IST, Rig, pill


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


def stock(rig, med):
    return rig.store.stock_get(med["id"])


def test_what_now_due_then_next(rig):
    med = rig.seed()
    rig.clock.at(8, 10)
    assert rig.ids(rig.turn("which medicine now"))[0] == "what_now.due"
    rig.turn("le li")
    rig.turn("haan")
    assert stock(rig, med) == 9
    rig.clock.at(15, 0)
    rig.seed(pill("Dolo", slots=("evening",)))
    assert rig.ids(rig.turn("which medicine now")) == ["what_now.next"]


def test_log_dose_needs_yes_and_applies_once(rig):
    med = rig.seed()
    rig.clock.at(8, 10)
    assert rig.ids(rig.turn("le li")) == ["dose.confirm_prompt"]
    assert stock(rig, med) == 10
    assert rig.ids(rig.turn("haan")) == ["dose.logged"]
    assert rig.ids(rig.turn("haan")) == ["confirm.expired"]
    assert stock(rig, med) == 9
    assert rig.statuses() == ["taken"]


def test_yes_after_expiry_changes_nothing(rig):
    med = rig.seed()
    rig.clock.at(8, 10)
    rig.turn("le li")
    rig.clock.current += timedelta(seconds=301)
    assert rig.ids(rig.turn("haan")) == ["confirm.expired"]
    assert stock(rig, med) == 10
    assert rig.statuses() == ["pending"]


def test_mixed_answer_asks_again_and_keeps_pending(rig):
    rig.seed()
    rig.clock.at(8, 10)
    rig.turn("le li")
    result = rig.turn("haan nahi")
    assert rig.ids(result) == ["confirm.ask_again"]
    assert result["action"]["type"] == "confirm" and result["action"]["pending_id"]
    assert rig.ids(rig.turn("haan")) == ["dose.logged"]


def test_retro_question_then_no_marks_missed(rig):
    rig.seed()
    rig.clock.at(12, 30)
    result = rig.turn(None, event="app_open")
    assert rig.ids(result) == ["dose.ask_retro"]
    assert rig.ids(rig.turn("nahi")) == ["dose.not_taken"]
    assert rig.statuses() == ["missed"]


def test_retro_yes_marks_taken_and_lowers_stock(rig):
    med = rig.seed()
    rig.clock.at(12, 30)
    rig.turn(None, event="app_open")
    rig.turn("haan")
    assert rig.statuses() == ["taken"] and stock(rig, med) == 9


def test_cancel_retro_waits_for_next_app_open(rig):
    rig.seed()
    rig.clock.at(12, 30)
    rig.turn(None, event="app_open")
    rig.turn("cancel")
    assert rig.ids(rig.turn("which medicine now")) != ["dose.ask_retro"]
    assert rig.ids(rig.turn(None, event="app_open")) == ["dose.ask_retro"]


def test_guardian_cannot_answer_patient_retro(rig):
    rig.seed()
    rig.clock.at(12, 30)
    rig.turn(None, event="app_open")
    assert rig.ids(rig.turn("haan", role="guardian")) == ["not_allowed"]
    assert rig.statuses() == ["pending"]
    assert rig.ids(rig.turn("haan")) == ["dose.logged"]


def test_guardian_cannot_replace_the_patients_dose_question(rig):
    med = rig.seed()
    rig.clock.at(8, 10)
    assert rig.ids(rig.turn("le li")) == ["dose.confirm_prompt"]
    assert rig.ids(rig.turn("Pan band karo", role="guardian")) == ["not_allowed"]
    assert rig.ids(rig.turn("haan")) == ["dose.logged"]
    assert rig.store.get_medicine(med["id"])["active"] and rig.statuses() == ["taken"]


def test_yes_cannot_apply_a_question_that_changed_after_it_was_read(rig):
    med = rig.seed()
    rig.clock.at(7, 0)
    rig.turn("stop Pan")
    read = rig.store.pending_get(rig.pid, rig.clock.now())
    rig.store.pending_put(rig.pid, "confirm_dose", {"dose_ids": [], "day": "2026-12-05", "slot": "morning"},
                          rig.clock.now() + timedelta(seconds=60))
    assert not rig.store.pending_clear(rig.pid, read["kind"], read["expires_at"])
    assert rig.store.pending_get(rig.pid, rig.clock.now())["kind"] == "confirm_dose"
    assert rig.store.get_medicine(med["id"])["active"]


def test_liquid_dose_leaves_stock_alone(rig):
    med = rig.seed(pill("Corex", unit="ml", amount=5), stock=0)
    rig.clock.at(8, 10)
    rig.turn("le li")
    rig.turn("haan")
    assert rig.statuses() == ["taken"] and rig.store.stock_events(med["id"]) == []


def test_stop_medicine_yes_ends_it(rig):
    med = rig.seed()
    rig.clock.at(8, 10)
    rig.store.ensure_doses(rig.pid, rig.clock.now().date())
    rig.clock.at(7, 0)
    assert rig.ids(rig.turn("stop Pan")) == ["stop.confirm_prompt"]
    assert rig.store.get_medicine(med["id"])["active"]
    assert rig.ids(rig.turn("haan")) == ["stop.done"]
    row = rig.store.get_medicine(med["id"])
    assert not row["active"] and row["end_date"] == "2026-12-05"
    assert rig.statuses() == ["skipped"]


def test_stop_medicine_no_changes_nothing(rig):
    med = rig.seed()
    rig.turn("stop Pan")
    rig.turn("nahi")
    assert rig.store.get_medicine(med["id"])["active"]


def test_slot_time_change_is_read_back_and_needs_a_yes(rig):
    before = rig.store.state_version(rig.pid)
    result = rig.turn("raat ka time badlo 9 baje")
    assert rig.ids(result) == ["slot.confirm_prompt"] and result["action"]["type"] == "confirm"
    assert rig.store.get_patient(rig.pid)["slot_times"]["night"] == "21:00"
    assert rig.ids(rig.turn("haan")) == ["slot.time_changed"]
    result = rig.turn("subah ka time badlo 7 baje")
    assert rig.store.get_patient(rig.pid)["slot_times"]["morning"] == "08:00"
    assert rig.ids(rig.turn("nahi")) == ["regimen.cancelled"]
    assert rig.store.get_patient(rig.pid)["slot_times"]["morning"] == "08:00"
    rig.turn("subah ka time badlo 7 baje")
    result = rig.turn("haan")
    assert rig.store.get_patient(rig.pid)["slot_times"]["morning"] == "07:00"
    assert result["state_version"] > before
    assert rig.ids(rig.turn("haan")) == ["confirm.expired"]


def test_slot_time_without_a_spoken_time_changes_nothing(rig):
    result = rig.turn("raat ka time badlo")
    assert rig.ids(result) == ["not_understood"]
    assert rig.store.get_patient(rig.pid)["slot_times"] == rig.patient["slot_times"]


def test_role_limits_and_guardian_tools(rig):
    rig.seed()
    assert rig.ids(rig.turn("adherence summary")) == ["not_allowed"]
    assert rig.ids(rig.turn("adherence summary", role="guardian")) == ["adherence.summary"]
    assert rig.ids(rig.turn("mujhe madad chahiye")) == ["notify.urgent_sent"]
    assert [a["kind"] for a in rig.store.list_alerts(rig.pid)] == ["need_help"]


def test_day_and_stock_status(rig):
    rig.seed()
    assert rig.ids(rig.turn("aaj ka schedule"))[0].startswith("what_now.")
    assert rig.ids(rig.turn("dawai ka stock")) == ["stock.status"]


def test_stock_status_says_no_stock_added_until_a_pack_is_added(rig):
    med = rig.seed(stock=0)
    texts = [t["text"] for t in rig.turn("dawai ka stock")["lines"]]
    assert any("no stock added yet" in t for t in texts) and not any("0 days" in t for t in texts)
    rig.store.stock_change(med["id"], 30, "pack", rig.clock.now())
    texts = [t["text"] for t in rig.turn("dawai ka stock")["lines"]]
    assert any("days left" in t for t in texts) and not any("no stock added yet" in t for t in texts)


def test_lines_are_stored_and_audio_url_follows_hosted_voice(tmp_path):
    hosted = Rig(tmp_path / "a", sarvam_api_key="k")
    line = hosted.turn("help")["lines"][0]
    assert hosted.store.spoken_get(line["key"])["text"] == line["text"]
    assert line["audio_url"] == f"/api/v2/audio/{line['key']}"
    assert "audio_url" not in Rig(tmp_path / "b").turn("help")["lines"][0]


def test_guardian_cannot_confirm_or_see_the_patients_stop_question(rig):
    med = rig.seed()
    rig.clock.at(7, 0)
    opened = rig.turn("stop Pan")
    assert rig.ids(opened) == ["stop.confirm_prompt"]
    for text in ("ok", "yes", "haan"):
        result = rig.turn(text, role="guardian")
        assert rig.ids(result) == ["not_allowed"] and result["action"]["pending_id"] is None
    assert rig.store.get_medicine(med["id"])["active"]
    answer = rig.turn("yes", role="guardian", pending_id=opened["action"]["pending_id"])
    assert answer["action"]["pending_id"] is None and rig.store.get_medicine(med["id"])["active"]
    assert rig.ids(rig.turn("stock status", role="guardian")) == ["stock.status"]
    assert rig.ids(rig.turn("haan")) == ["stop.done"]
    assert not rig.store.get_medicine(med["id"])["active"]


def test_guardian_cannot_replace_any_open_patient_question(rig):
    rig.seed()
    rig.clock.at(7, 0)
    rig.turn("stop Pan")
    assert rig.ids(rig.turn("stock add karna hai", role="guardian")) == ["not_allowed"]
    assert rig.ids(rig.turn("haan")) == ["stop.done"]


def test_yes_with_a_request_in_it_still_routes_but_a_bare_yes_is_stale(rig):
    rig.seed()
    rig.clock.at(7, 0)
    assert rig.ids(rig.turn("yes, which medicine now"))[0] == "what_now.due"
    assert rig.ids(rig.turn("yes")) == ["confirm.expired"]


def test_logging_a_slot_ignores_doses_older_than_a_day(rig):
    rig.seed(pill("Pan", duration_days=1))
    rig.clock.at(10, 0, days=1)
    assert rig.ids(rig.turn("subah ki le li")) == ["dose.nothing_pending"]
    assert rig.statuses() == ["pending"]


# ------------------------------------------------------------ patient messages to the guardian

TOKEN = "ExponentPushToken[family]"


@pytest.fixture
def pushrig(rig):
    rig.push = FakePush()
    rig.ctx.push_client = rig.push.client
    rig.store.update_device(rig.devices["guardian"]["id"], push_token=TOKEN)
    return rig


def kinds(rig):
    return [a["kind"] for a in rig.store.list_alerts(rig.pid)]


def test_bare_tell_my_family_asks_what_and_stores_nothing(rig):
    assert rig.ids(rig.turn("tell my family")) == ["notify.ask_what"]
    assert kinds(rig) == []
    assert rig.ids(rig.turn("tell my family I am fine")) == ["notify.well_sent"]
    assert kinds(rig) == ["doing_well"]


def test_third_doing_well_in_a_local_day_is_refused_and_the_next_day_is_allowed(rig):
    rig.clock.current = datetime(2026, 12, 5, 23, 50, tzinfo=IST)
    assert rig.ids(rig.turn("tell my family I am fine")) == ["notify.well_sent"]
    assert rig.ids(rig.turn("tell my family I am fine")) == ["notify.well_sent"]
    assert rig.ids(rig.turn("tell my family I am fine")) == ["notify.well_limit"]
    assert kinds(rig) == ["doing_well", "doing_well"]
    rig.clock.current = datetime(2026, 12, 6, 0, 10, tzinfo=IST)
    assert rig.ids(rig.turn("tell my family I am fine")) == ["notify.well_sent"]
    assert kinds(rig) == ["doing_well"] * 3
    assert rig.ids(rig.turn("tell my family I am fine")) == ["notify.well_sent"]
    assert rig.ids(rig.turn("tell my family I am fine")) == ["notify.well_limit"]
    assert rig.ids(rig.turn("I feel sick")) == ["notify.urgent_sent"]


def test_urgent_words_go_out_over_a_due_retro_and_an_open_question(rig):
    rig.seed()
    rig.clock.at(12, 30)
    assert rig.ids(rig.turn("help me")) == ["notify.urgent_sent"]
    assert rig.ids(rig.turn(None, event="app_open")) == ["dose.ask_retro"]
    assert rig.ids(rig.turn("tabiyat theek nahi hai")) == ["notify.urgent_sent"]
    assert rig.statuses() == ["pending"]
    assert rig.ids(rig.turn("nahi")) == ["dose.not_taken"]
    assert kinds(rig) == ["need_help", "unwell"]


def test_an_urgent_turn_bumps_the_state_version_so_the_phone_reloads(rig):
    before = rig.store.state_version(rig.pid)
    assert rig.turn("I feel sick")["state_version"] > before


def test_same_urgent_kind_within_ten_minutes_is_not_sent_again(pushrig):
    assert pushrig.ids(pushrig.turn("I feel sick")) == ["notify.urgent_sent"]
    pushrig.clock.current += timedelta(minutes=9)
    assert pushrig.ids(pushrig.turn("bukhar hai")) == ["notify.already_sent"]
    assert pushrig.ids(pushrig.turn("help me")) == ["notify.urgent_sent"]
    pushrig.clock.current += timedelta(minutes=11)
    assert pushrig.ids(pushrig.turn("I feel sick")) == ["notify.urgent_sent"]
    assert kinds(pushrig) == ["unwell", "need_help", "unwell"]
    assert len(pushrig.push.messages) == 3


def test_urgent_turn_pushes_at_once_with_high_priority_and_quoted_words(pushrig):
    pushrig.store.update_device(pushrig.devices["guardian"]["id"], language="hi")
    pushrig.turn("mujhe  chakkar\taa raha hai " + "x" * 300)
    msg = pushrig.push.messages[0]
    assert (msg["priority"], msg["sound"], msg["interruptionLevel"]) == ("high", "default", "time-sensitive")
    assert "channelId" not in msg and "तबीयत ठीक नहीं" in msg["body"] and "उनके शब्दों में" in msg["body"]
    words = msg["body"].split('"')[1]
    assert words.startswith("mujhe chakkar aa raha hai x") and len(words) == 200
    alert = pushrig.store.list_alerts(pushrig.pid)[0]
    assert alert["payload"] == {"urgent": True, "words": words} and alert["delivered_at"] is not None


def test_doing_well_push_has_no_priority_fields_and_no_words(pushrig):
    pushrig.turn("tell my family I am fine")
    msg = pushrig.push.messages[0]
    assert not {"priority", "sound", "interruptionLevel", "channelId"} & set(msg)
    assert pushrig.store.list_alerts(pushrig.pid)[0]["payload"] == {"urgent": False}
    assert "In their words" not in msg["body"]


def test_failed_push_leaves_the_alert_undelivered_and_the_turn_replies(pushrig):
    pushrig.push.dead.add(TOKEN)
    assert pushrig.ids(pushrig.turn("I feel sick")) == ["notify.urgent_sent"]
    assert pushrig.store.list_alerts(pushrig.pid)[0]["delivered_at"] is None

    def boom(*a, **k):
        raise RuntimeError("network")

    pushrig.ctx.push_client = type("C", (), {"post": boom})()
    pushrig.store.update_device(pushrig.devices["guardian"]["id"], push_token=TOKEN)
    assert pushrig.ids(pushrig.turn("help me")) == ["notify.urgent_sent"]
    assert [a["delivered_at"] for a in pushrig.store.list_alerts(pushrig.pid)] == [None, None]


def test_medicine_out_names_the_stocked_medicine_and_zeroes_its_stock(pushrig):
    med = pushrig.seed(pill("Pan"), stock=10)
    other = pushrig.seed(pill("Dolo"), stock=5)
    pushrig.turn("meri Pan dawai khatam ho gayi")
    assert pushrig.store.stock_get(med["id"]) == 0 and pushrig.store.stock_get(other["id"]) == 5
    assert pushrig.store.stock_events(med["id"])[-1]["reason"] == "patient_out"
    alert = pushrig.store.list_alerts(pushrig.pid)[0]
    assert alert["kind"] == "medicine_out" and alert["payload"]["medicine_id"] == med["id"]
    assert "run out of Pan" in pushrig.push.messages[0]["body"]


def test_medicine_out_without_stock_or_name_changes_no_stock(pushrig):
    empty = pushrig.seed(pill("Pan"), stock=0)
    pushrig.turn("Pan khatam ho gayi dawai khatam")
    assert [e["reason"] for e in pushrig.store.stock_events(empty["id"])] == []
    assert "medicine_id" in pushrig.store.list_alerts(pushrig.pid)[0]["payload"]
    pushrig.clock.current += timedelta(minutes=20)
    pushrig.turn("medicine ran out")
    last = pushrig.store.list_alerts(pushrig.pid)[-1]
    assert "medicine_id" not in last["payload"] and "run out of medicine." in pushrig.push.messages[-1]["body"]


def _urgent_turn(rig, defer=None):
    patient = rig.store.get_patient(rig.pid)
    inputs = {"transcript": "I feel sick", "event": "press", "stt": "device"}
    return handle_turn(rig.ctx, rig.devices["patient"], patient, inputs, defer=defer)


def test_urgent_push_waits_until_after_the_reply_when_deferred(pushrig):
    queued = []
    out = _urgent_turn(pushrig, defer=queued.append)
    assert [ln["text"] for ln in out["lines"]] and kinds(pushrig) == ["unwell"]
    assert pushrig.push.messages == [] and len(queued) == 1
    queued[0]()
    assert len(pushrig.push.messages) == 1


def test_urgent_push_stays_inline_on_vercel(pushrig):
    pushrig.ctx.settings = replace(pushrig.ctx.settings, on_vercel=True)
    queued = []
    _urgent_turn(pushrig, defer=queued.append)
    assert queued == [] and len(pushrig.push.messages) == 1


def test_spoken_medicine_time_is_read_back_then_saved_on_yes(rig):
    med = rig.seed(pill("Pan", strength="40 mg"))
    before = rig.store.state_version(rig.pid)
    result = rig.turn("Pan 40 subah 8:30 baje")
    assert rig.ids(result) == ["medicine_time.confirm_prompt"] and result["action"]["type"] == "confirm"
    assert "8:30 AM" in result["lines"][0]["text"] and rig.store.get_medicine(med["id"])["item"].get("times") is None
    assert rig.ids(rig.turn("nahi")) == ["regimen.cancelled"]
    assert rig.store.get_medicine(med["id"])["item"].get("times") is None
    rig.turn("set Pan 40 for 8:30 in the morning")
    result = rig.turn("haan")
    assert rig.ids(result) == ["medicine_time.changed"] and result["state_version"] > before
    assert rig.store.get_medicine(med["id"])["item"]["times"] == {"morning": "08:30"}
    assert rig.store.get_patient(rig.pid)["slot_times"] == rig.patient["slot_times"]


def test_a_two_period_medicine_without_a_period_asks_which_then_confirms(rig):
    med = rig.seed(pill("Dolo", slots=("morning", "night")))
    assert rig.ids(rig.turn("Dolo 10 baje")) == ["medicine_time.which_slot"]
    assert rig.ids(rig.turn("kuch bhi")) == ["medicine_time.which_slot"]
    assert rig.ids(rig.turn("raat")) == ["medicine_time.confirm_prompt"]
    assert rig.ids(rig.turn("haan")) == ["medicine_time.changed"]
    assert rig.store.get_medicine(med["id"])["item"]["times"] == {"night": "22:00"}


def test_a_period_the_medicine_is_not_taken_in_changes_nothing(rig):
    med = rig.seed(pill("Pan", slots=("morning",)))
    assert rig.ids(rig.turn("Pan raat 10 baje")) == ["not_understood"]
    assert rig.store.get_medicine(med["id"])["item"].get("times") is None


def test_what_now_names_the_period_only_without_an_own_time_and_the_time_with_one(rig):
    med = rig.seed(pill("Pan", slots=("evening",)))
    rig.clock.at(5, 0)
    text = " ".join(line["text"] for line in rig.turn("which medicine now")["lines"])
    assert "evening" in text and not re.search(r"\d:\d", text) and "At " not in text
    rig.store.set_medicine_times(med["id"], {"evening": "19:30"})
    result = rig.turn("which medicine now")
    assert rig.ids(result) == ["what_now.next"]
    assert " ".join(line["text"] for line in result["lines"]).endswith("At 7:30 PM.")


def test_own_time_moves_when_a_medicine_is_due_and_says_the_time(rig):
    med = rig.seed(pill("Pan", slots=("morning",)))
    rig.clock.at(7, 0)
    assert rig.ids(rig.turn("which medicine now"))[0] == "what_now.due"
    rig.store.set_medicine_times(med["id"], {"morning": "09:30"})
    assert rig.ids(rig.turn("which medicine now")) == ["what_now.next"]
    rig.clock.at(9, 40)
    result = rig.turn("which medicine now")
    assert rig.ids(result)[0] == "what_now.due" and any(line["text"] == "At 9:30 AM." for line in result["lines"])


def test_a_tapped_reminder_says_what_to_take_and_what_comes_after(rig):
    rig.seed(pill("Pan", slots=("morning", "night")))
    rig.clock.at(8, 5)
    ids = rig.ids(rig.turn(None, event="notification"))
    assert ids[:2] == ["what_now.due", "what_now.then"]


def test_a_written_clock_time_without_a_time_word_is_a_time_change(rig):
    rig.seed(pill("Dolo", slots=("morning", "night")))
    # 2:10 is the afternoon, and Dolo is taken morning and night, so nothing is saved.
    assert rig.ids(rig.turn("Dolo mere ko 2:10 pe leni hai")) == ["medicine_time.outside"]
    assert rig.ids(rig.turn("Dolo mere ko 9:30 pe leni hai")) == ["medicine_time.which_slot"]


def test_and_after_that_names_the_dose_after_the_next_one(rig):
    rig.seed(pill("Pan", slots=("morning", "night")))
    rig.clock.at(6, 0)
    first = " ".join(l["text"] for l in rig.turn("which medicine next")["lines"])
    after = " ".join(l["text"] for l in rig.turn("and after that?")["lines"])
    assert "morning" in first and "night" in after


def test_a_yes_heard_in_gujarati_script_still_confirms(rig):
    med = rig.seed(pill("Pan", slots=("morning",)))
    assert rig.ids(rig.turn("Pan subah 8:30 baje")) == ["medicine_time.confirm_prompt"]
    assert rig.ids(rig.turn("હા.")) == ["medicine_time.changed"]
    assert rig.store.get_medicine(med["id"])["item"]["times"] == {"morning": "08:30"}


def test_a_night_time_said_with_an_afternoon_clock_is_refused(rig):
    med = rig.seed(pill("Pan", slots=("morning", "night")))
    for said in ("Pan raat 3:30 pm baje", "Pan raat 2 baje"):
        result = rig.turn(said)
        assert rig.ids(result) == ["medicine_time.not_in_slot"]
        assert "afternoon, not the night" in result["lines"][0]["text"]
    assert rig.ids(rig.turn("Pan raat 9 baje")) == ["medicine_time.confirm_prompt"]
    assert rig.store.get_medicine(med["id"])["item"].get("times") is None


def test_a_time_with_no_medicine_name_heard_asks_which_medicine(rig):
    rig.seed(pill("Pan", slots=("morning", "night")))
    dolo = rig.seed(pill("Dolo", slots=("morning", "night")))
    # The recogniser heard "Pan 40" as "45"; the dose word "1 goli" is not the time.
    assert rig.ids(rig.turn("45 raat 9 baje leni hai")) == ["medicine_time.which_med"]
    result = rig.turn("Dolo")
    assert rig.ids(result) == ["medicine_time.confirm_prompt"] and "9:00 PM" in result["lines"][0]["text"]
    rig.turn("haan")
    assert rig.store.get_medicine(dolo["id"])["item"]["times"] == {"night": "21:00"}
    assert "10:00 PM" in rig.turn("Dolo raat ko 1 goli khane ke baad 10 baje")["lines"][0]["text"]
