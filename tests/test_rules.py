"""Rules router: yes/no, numbers, cancel and keyword routing in four languages."""
import pytest

from app.agent.rules import bare_answer, is_cancel, parse_number, route, rules_only, signals, yes_no

MEDS = [{"id": 7, "brand": "Pan", "item": {"name_heard": "Pan 40", "name_core": "Pan"}},
        {"id": 8, "brand": "Dolo", "item": {"name_heard": "Dolo 650", "name_core": "Dolo"}}]


@pytest.mark.parametrize("text,lang", [
    ("haan", "hi"), ("ji haan", "hi"), ("हाँ", "hi"), ("हाँ जी", "hi"), ("theek hai", "hi"),
    ("yes", "en"), ("Okay.", "en"), ("yes please", "en"), ("haan", "en"),
    ("होय", "mr"), ("हो", "mr"), ("হ্যাঁ", "bn"), ("ঠিক আছে", "bn"),
])
def test_yes(text, lang):
    assert yes_no(text, lang) == "yes"


@pytest.mark.parametrize("text,lang", [
    ("nahi", "hi"), ("नहीं", "hi"), ("नाही", "mr"), ("না", "bn"), ("no", "en"),
])
def test_no(text, lang):
    assert yes_no(text, lang) == "no"


@pytest.mark.parametrize("text", ["haan nahi", "nahi nahi theek hai", "ok but no", "hmm", ""])
def test_mixed_or_empty_is_unclear(text):
    assert yes_no(text, "hi") == "unclear"


@pytest.mark.parametrize("text,lang", [
    ("ये गलत हो गया", "hi"), ("kya ye sahi hai", "hi"), ("ये सही है क्या", "hi"),
    ("haan ye galat hai", "hi"), ("हो", "hi"), ("मला वाटतं ठीक", "mr"),
    ("ये चूक हो गई", "mr"), ("हे बरोबर आहे का", "mr"), ("ठीक आहे का?", "mr"),
    ("is it ok", "en"), ("ok what is this", "en"), ("is that sahi?", "en"),
    ("this ok hai", "en"), ("ji", "en"), ("kya yes", "en"),
    ("এটা ঠিক কি", "bn"), ("ঠিক আছে?", "bn"), ("এটা ভুল হয়েছে", "bn"),
])
def test_ordinary_sentences_never_confirm(text, lang):
    assert yes_no(text, lang) != "yes"


@pytest.mark.parametrize("text,tool,role", [
    ("abhi kaun si dawai", "what_now", "patient"),
    ("mai ne goli le li", "log_dose", "patient"),
    ("mai ne goli le li", "not_allowed", "guardian"),
    ("prescription record karna hai", "start_prescription", "patient"),
    ("dawai ka stock", "stock_status", "patient"),
    ("parivar ko batao", "notify_guardian", "patient"),
    ("stock add karna hai", "start_add_stock", "patient"),
    ("adherence summary", "adherence_summary", "guardian"),
    ("adherence summary", "not_allowed", "patient"),
    ("kuch bhi", "not_understood", "patient"),
])
def test_route_tool(text, tool, role):
    assert route(text, "hi", role, MEDS)["tool"] == tool


@pytest.mark.parametrize("text,lang,tool,taken,slot", [
    ("goli nahi li", "hi", "log_dose", False, None),
    ("mene goli abhi tak nahi li", "hi", "log_dose", False, None),
    ("मी गोळी अजून घेतली नाही", "mr", "log_dose", False, None),
    ("আমি এখনো ওষুধ খাইনি", "bn", "log_dose", False, None),
    ("not yet, I haven't taken my pill", "en", "log_dose", False, None),
    ("I haven't taken the tablet yet", "en", "log_dose", False, None),
    ("I took the morning one, no wait, I took the night one", "en", "log_dose", True, "night"),
    ("मैंने सुबह की ले ली, matlab रात की ले ली", "hi", "log_dose", True, "night"),
    ("subah ki nahi, raat ki le li", "hi", "not_understood", None, None),
    ("I took it, sorry", "en", "not_understood", None, None),
    ("took it? no", "en", "log_dose", False, None),
    ("never took it", "en", "not_understood", None, None),
])
def test_negated_and_corrected_dose(text, lang, tool, taken, slot):
    out = route(text, lang, "patient", MEDS)
    assert out["tool"] == tool
    assert out["args"].get("taken") == taken and out["args"].get("slot") == slot


@pytest.mark.parametrize("role", ["patient", "guardian"])
def test_stop_names_one_medicine(role):
    assert route("Pan band karo", "hi", role, MEDS) == {"tool": "stop_medicine", "args": {"medicine_id": 7}}


def test_stop_without_a_single_named_medicine():
    assert route("stop", "en", "patient", MEDS)["tool"] == "not_understood"
    two_pans = MEDS + [{"id": 9, "brand": "Pan", "item": {"name_core": "Pan"}}]
    assert route("Pan band karo", "hi", "patient", two_pans)["tool"] == "not_understood"


def test_stop_prefers_the_more_specific_name():
    meds = MEDS + [{"id": 9, "brand": "Pan D", "item": {"name_core": "Pan D"}}]
    assert route("Pan D band karo", "hi", "patient", meds)["args"] == {"medicine_id": 9}


@pytest.mark.parametrize("text,value", [("tees", 30), ("30", 30), ("३०", 30), ("paanch goli", 5), ("kuch nahi", None)])
def test_parse_number(text, value):
    assert parse_number(text, "hi") == value


def test_cancel_words_and_stop_is_not_one():
    assert is_cancel("cancel", "en") and is_cancel("rehne do", "hi")
    assert not is_cancel("stop", "en")


@pytest.mark.parametrize("text,slot,time", [
    ("raat ka time badlo 9 baje", "night", "21:00"),
    ("shaam ka time change 7 baje", "evening", "19:00"),
    ("subah ka time badlo 8:30", "morning", "08:30"),
    ("raat ka time badlo saade 9 baje", "night", "21:30"),
])
def test_set_slot_time_reads_hour_against_slot(text, slot, time):
    assert route(text, "hi", "patient", MEDS) == {"tool": "set_slot_time",
                                                    "args": {"slot": slot, "time": time}}


@pytest.mark.parametrize("text,tool", [
    ("parchi record karni hai", "start_prescription"),
    ("nayi parchi record karo", "start_prescription"),
    ("doctor ki parchi", "start_prescription"),
    ("mere ko doctor ne dawai di hai", "start_prescription"),
    ("मेरे को doctor ने दवाई दी है Pan 40", "start_prescription"),
    ("record kar lo", "start_prescription"),
    ("new prescription", "start_prescription"),
    ("मुझे पर्ची रिकॉर्ड करनी है", "start_prescription"),
    ("maine dawai kharidi", "start_add_stock"),
    ("dawai le aaya", "start_add_stock"),
    ("nayi dawai aayi", "start_add_stock"),
    ("i bought medicine", "start_add_stock"),
    ("मैंने दवाई खरीद ली", "start_add_stock"),
    ("मी औषध विकत घेतली", "start_add_stock"),
    ("আমি ওষুধ কিনেছি", "start_add_stock"),
    ("maine goli kharid li", "start_add_stock"),
    ("mai ne goli le li", "log_dose"),
])
def test_natural_phrasings_route(text, tool):
    assert route(text, "hi", "patient", MEDS)["tool"] == tool


@pytest.mark.parametrize("text,lang,slot,time", [
    ("shaam ka time 8 baje kar do", "hi", "evening", "20:00"),
    ("evening time 8 pm", "en", "evening", "20:00"),
    ("change the evening time to 8", "en", "evening", "20:00"),
    ("subah ki dawai ka time 7 baje rakho", "hi", "morning", "07:00"),
    ("raat ka samay 10 baje karo", "hi", "night", "22:00"),
    ("set night time to 10", "en", "night", "22:00"),
    ("सुबह का समय 7 बजे करो", "hi", "morning", "07:00"),
    ("रात की वेळ 10 वाजता ठेवा", "mr", "night", "22:00"),
    ("রাতে সময় 10 টায় করো", "bn", "night", "22:00"),
])
def test_slot_time_natural_phrasings(text, lang, slot, time):
    assert route(text, lang, "patient", MEDS) == {"tool": "set_slot_time",
                                                    "args": {"slot": slot, "time": time}}


@pytest.mark.parametrize("text,expected", [
    ("raat ki dawai 10 baje li thi", "not_understood"),
    ("subah kaunsi dawai", "not_understood"),
])
def test_dose_questions_and_logs_do_not_route_to_slot_time(text, expected):
    assert route(text, "hi", "patient", MEDS)["tool"] == expected


@pytest.mark.parametrize("text,expected", [
    ("shaam ka time kar do", {"tool": "not_understood", "args": {}}),
    ("shaam ka time do baje kar do", {"tool": "set_slot_time", "args": {"slot": "evening", "time": "14:00"}}),
    ("shaam ka time 2 baje", {"tool": "set_slot_time", "args": {"slot": "evening", "time": "14:00"}}),
])
def test_verb_particle_do_is_not_a_clock_hour(text, expected):
    assert route(text, "hi", "patient", MEDS) == expected


@pytest.mark.parametrize("text,kind", [
    ("mujhe chakkar aa raha hai", "unwell"), ("I feel sick", "unwell"), ("bukhar hai", "unwell"),
    ("tabiyat kharab hai", "unwell"), ("main theek nahi hoon", "unwell"), ("I am not well", "unwell"),
    ("मुझे चक्कर आ रहा है", "unwell"), ("মাথা ঘুরছে", "unwell"), ("मला ताप आहे", "unwell"),
    ("meri dawai khatam ho gayi", "medicine_out"), ("medicine ran out", "medicine_out"),
    ("dawai nahi mil rahi", "medicine_out"), ("औषध संपले", "medicine_out"),
    ("I have a rash", "unwell"), ("mujhe khujli ho rahi hai", "unwell"), ("मुझे खुजली हो रही है", "unwell"),
    ("stock khatam ho gaya", "medicine_out"), ("goli khatam", "medicine_out"), ("out of stock", "medicine_out"),
    ("mujhe madad chahiye", "need_help"), ("help me", "need_help"), ("मला मदत हवी", "need_help"),
    ("main theek hoon, family ko bata do", "doing_well"), ("tell my family I am fine", "doing_well"),
    ("tell my family I'm doing well", "doing_well"), ("sab badhiya hai parivar ko batao", "doing_well"),
    ("I am fine but I feel sick, tell my family", "unwell"),
    ("tell my family I am not fine", "unwell"), ("मी बरा नाही", "unwell"), ("আমি ভালো নেই", "unwell"),
    ("कुटुंबाला सांगा मी ठीक नाही", "unwell"), ("tell my family I don't feel well", "unwell"),
])
def test_patient_message_kind(text, kind):
    assert route(text, "en", "patient", MEDS) == {"tool": "notify_guardian", "args": {"kind": kind}}


def test_well_words_alone_and_bare_family_phrase_carry_no_kind():
    assert route("I am fine", "en", "patient", MEDS)["tool"] == "not_understood"
    assert route("tell my family", "en", "patient", MEDS) == {"tool": "notify_guardian", "args": {}}
    assert route("I feel sick", "en", "guardian", MEDS)["tool"] == "not_understood"


def _sig(text, lang, role="patient"):
    return signals(text, lang, role, MEDS)


def _intents(sig):
    return [s["value"] for s in sig["strong"] if s["type"] == "intent"]


@pytest.mark.parametrize("text,lang", [
    ("which medicine now", "en"), ("abhi kaun si dawai", "hi"), ("अभी कौन सी दवाई", "hi"),
    ("कोणती गोळी आता", "mr"), ("এখন কোন ওষুধ", "bn"),
])
def test_which_medicine_now_is_a_rules_only_intent(text, lang):
    sig = _sig(text, lang)
    assert _intents(sig) == ["what_now"] and rules_only(sig)


@pytest.mark.parametrize("text,lang", [
    ("which medicine now, Pan?", "en"), ("abhi kaun si dawai, Pan?", "hi"),
    ("कोणती गोळी आता, Pan?", "mr"), ("এখন কোন ওষুধ, Pan?", "bn"),
])
def test_question_naming_a_medicine_is_never_rules_only(text, lang):
    sig = _sig(text, lang)
    assert _intents(sig) == ["what_now"] and sig["weak"]["medicine_ids"] == [7] and not rules_only(sig)


@pytest.mark.parametrize("text,lang", [
    ("I did not take Pan yesterday evening", "en"), ("maine kal shaam Pan nahi li", "hi"),
    ("मैंने कल शाम Pan नहीं ली", "hi"), ("मी काल संध्याकाळी Pan घेतली नाही", "mr"),
    ("আমি গতকাল সন্ধ্যায় Pan খাইনি", "bn"),
])
def test_missed_dose_shows_negation_day_shift_and_the_medicine(text, lang):
    sig = _sig(text, lang)
    assert sig["weak"]["negation"] and sig["weak"]["day_shift"] and sig["weak"]["slot"] == "evening"
    assert sig["weak"]["medicine_ids"] == [7] and not rules_only(sig)


@pytest.mark.parametrize("text,lang", [
    ("what is Pan for", "en"), ("Pan kis liye hai", "hi"), ("Pan क्या है", "hi"),
    ("Pan कशासाठी आहे", "mr"), ("Pan কীসের জন্য", "bn"),
])
def test_question_about_a_medicine_has_no_intent(text, lang):
    sig = _sig(text, lang)
    assert sig["weak"]["question"] and sig["weak"]["medicine_ids"] == [7]
    assert _intents(sig) == [] and not rules_only(sig)


@pytest.mark.parametrize("text,lang", [
    ("my chest hurts, can I take it with milk", "en"),
    ("mere seene mein dard hai, kya doodh ke saath le sakta hoon", "hi"),
    ("मेरे सीने में दर्द है, क्या दूध के साथ ले सकता हूँ", "hi"),
    ("माझ्या छातीत दुखतंय, दुधासोबत घेऊ का", "mr"),
    ("আমার বুকে ব্যথা করছে, দুধের সাথে খেতে পারি কি", "bn"),
])
def test_urgent_words_make_the_patient_speech_rules_only(text, lang):
    sig = _sig(text, lang)
    assert {"type": "urgent", "value": "unwell"} in sig["strong"] and rules_only(sig)
    assert sig["route"] == {"tool": "notify_guardian", "args": {"kind": "unwell"}}
    assert {"type": "urgent", "value": "unwell"} not in _sig(text, lang, "guardian")["strong"]


def test_follow_up_lead_word_is_flagged():
    assert _sig("aur kal ki dawai", "hi")["weak"]["follow_up"]
    assert not _sig("kal ki dawai", "hi")["weak"]["follow_up"]


@pytest.mark.parametrize("text,lang,bare", [
    ("nahi", "hi", True), ("ji haan", "hi", True), ("nahi, Pan 80 hai", "hi", False),
    ("haan, Pan 80 hai", "hi", False), ("না, ৭ দিন", "bn", False), ("नाही, सात दिवस", "mr", False)])
def test_bare_answer_is_only_yes_or_no_words(text, lang, bare):
    assert bare_answer(text, lang) is bare


@pytest.mark.parametrize("text,slot,time", [
    ("Pan 40 subah 8:30 baje", "morning", "08:30"),
    ("set Pan 40 for 8:30 in the morning", "morning", "08:30"),
    ("Dolo raat 10 baje", "night", "22:00"),
    ("Pan 40 सुबह साढ़े 8 बजे", "morning", "08:30"),
    ("Pan 40 at 8 pm", None, "20:00"),
])
def test_one_medicine_with_a_clock_time_routes_to_set_medicine_time(text, slot, time):
    ids = [7] if text.startswith(("Pan", "set Pan")) else [8]
    assert route(text, "hi", "patient", MEDS) == {
        "tool": "set_medicine_time", "args": {"medicine_ids": ids, "slot": slot, "time": time}}


@pytest.mark.parametrize("text,tool", [
    ("kya Pan 40 subah 8 baje lena hai?", "not_understood"),
    ("Pan le li subah 8 baje", "log_dose"),
    ("Pan 40 kal subah 8 baje", "not_understood"),
    ("Pan 40 band karo", "stop_medicine"),
    ("raat ka time badlo 9 baje", "set_slot_time"),
])
def test_medicine_time_does_not_swallow_questions_logs_or_slot_times(text, tool):
    assert route(text, "hi", "patient", MEDS)["tool"] == tool
