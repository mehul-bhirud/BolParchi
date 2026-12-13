"""Replies follow the language the patient speaks, past a guard against stray words."""
import pytest

from tests.api_support import Api, wav_bytes


def _said(text, code, prob):
    return {"transcript": text, "language_code": code, "language_probability": prob}


def _lang(api, name):
    return api.call(name, "GET", "/me").json()["device"]["language"]


@pytest.fixture
def keyed(tmp_path):
    api = Api(tmp_path, sarvam_api_key="test-key")
    api.register("patient", language="en")
    return api


def test_confident_speech_switches_the_reply_language(keyed):
    keyed.stt.transcripts = [_said("abhi kaun si dawai leni hai", "hi-IN", 0.95)]
    r = keyed.turn("patient", audio=wav_bytes())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["language"] == "hi" and all(line["language"] == "hi" for line in body["lines"])
    assert _lang(keyed, "patient") == "hi"


@pytest.mark.parametrize("turns, expected", [
    ([("abhi kaun si dawai leni hai", 0.6)], "en"),
    ([("abhi kaun si dawai leni hai", 0.6), ("aaj ka schedule batao na", 0.6)], "hi"),
    ([("haan", 0.99)], "en"),
])
def test_guard_needs_confidence_or_two_turns_and_never_one_word(keyed, turns, expected):
    keyed.stt.transcripts = [_said(text, "hi-IN", prob) for text, prob in turns]
    for _ in turns:
        body = keyed.turn("patient", audio=wav_bytes()).json()
    assert body["language"] == expected and _lang(keyed, "patient") == expected


def test_answer_to_an_open_question_never_switches(keyed):
    keyed.stt.transcripts = [_said("haan maine dawai le li hai", "hi-IN", 0.99)]
    body = keyed.turn("patient", audio=wav_bytes(), pending_id="p1").json()
    assert body["language"] == "en"


def test_sarvam_rejecting_detection_falls_back_to_the_set_language(tmp_path):
    api = Api(tmp_path, sarvam_api_key="test-key")
    api.stt.reject_unknown = True
    api.stt.transcripts = ["which medicine now"]
    api.register("patient", language="en")
    r = api.turn("patient", audio=wav_bytes())
    assert r.status_code == 200 and r.json()["debug"]["stt"] == "sarvam"
    assert r.json()["language"] == "en"


@pytest.mark.parametrize("device_lang, patient_lang, text, expected", [
    ("hi", "hi", "এখন কোন ওষুধ খেতে হবে", "bn"),
    ("en", "mr", "आता कोणते औषध घ्यायचे आहे", "mr"),
    ("en", "en", "अभी कौन सी दवाई लेनी है", "hi"),
    ("hi", "hi", "which medicine should I take now", "hi"),
    ("en", "en", "abhi kaun si dawai leni hai", "en"),
])
def test_typed_text_is_detected_by_script(tmp_path, device_lang, patient_lang, text, expected):
    api = Api(tmp_path)
    api.register("patient", language=patient_lang)
    if device_lang != patient_lang:
        api.call("patient", "PATCH", "/device", json={"language": device_lang})
    body = api.turn("patient", text=text).json()
    assert body["language"] == expected


def test_auto_language_off_never_switches(tmp_path):
    api = Api(tmp_path, auto_language=False)
    api.register("patient", language="en")
    assert api.turn("patient", text="अभी कौन सी दवाई लेनी है").json()["language"] == "en"
