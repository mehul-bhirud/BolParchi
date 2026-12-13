import io
import json
import wave
from types import SimpleNamespace

import httpx
import pytest

from app.stt import SttFailed, transcribe

SETTINGS = SimpleNamespace(sarvam_api_key="sk-sarvam")
RATE = 8000


def make_wav(seconds):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"\x01\x00" * int(RATE * seconds))
    return out.getvalue()


def wav_seconds(data):
    with wave.open(io.BytesIO(data), "rb") as w:
        return w.getnframes() / w.getframerate()


def fake_sarvam(transcripts=None, fail_on=None, status=200):
    """A client that answers each call in order and records the multipart requests."""
    calls = []

    def handler(request):
        calls.append(request)
        n = len(calls)
        if n == fail_on:
            return httpx.Response(500, json={"error": "boom"})
        text = (transcripts or ["t%d" % n] * 9)[n - 1]
        return httpx.Response(status, json={"transcript": text})

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def fields(request):
    """Form field names to values, and the audio part, from a multipart body."""
    body = request.content
    boundary = request.headers["content-type"].split("boundary=")[1].encode()
    out, audio = {}, None
    for part in body.split(b"--" + boundary)[1:-1]:
        head, _, value = part.partition(b"\r\n\r\n")
        value = value[:-2]
        name = head.split(b'name="')[1].split(b'"')[0].decode()
        if b"filename=" in head:
            audio = value
        else:
            out[name] = value.decode()
    return out, audio


def test_short_wav_makes_one_call_with_model_mode_language_and_key():
    client, calls = fake_sarvam(["haan le li"])
    text = transcribe(SETTINGS, make_wav(3), "hi", ["Pan"], client=client)
    assert text == "haan le li" and len(calls) == 1
    request = calls[0]
    assert request.headers["api-subscription-key"] == "sk-sarvam"
    assert str(request.url) == "https://api.sarvam.ai/speech-to-text"
    form, audio = fields(request)
    assert form["model"] == "saaras:v4" and form["mode"] == "codemix"
    assert form["language_code"] == "hi-IN" and json.loads(form["keyterms"]) == ["Pan"]
    assert wav_seconds(audio) == pytest.approx(3)


def test_long_wav_is_split_in_order_and_joined():
    client, calls = fake_sarvam(["one", "two", "three"])
    assert transcribe(SETTINGS, make_wav(70), "en", [], client=client) == "one two three"
    lengths = [wav_seconds(fields(c)[1]) for c in calls]
    assert lengths == [pytest.approx(29), pytest.approx(29), pytest.approx(12)]
    assert "keyterms" not in fields(calls[0])[0]


def test_keyterms_are_distinct_limited_to_50_and_64_characters():
    client, calls = fake_sarvam()
    terms = ["Pan", "Pan", "x" * 65] + [f"Med{i}" for i in range(60)]
    transcribe(SETTINGS, make_wav(1), "hi", terms, client=client)
    sent = json.loads(fields(calls[0])[0]["keyterms"])
    assert len(sent) == 50 and len(set(sent)) == 50 and sent[0] == "Pan"
    assert all(len(t) <= 64 for t in sent)


def test_failure_on_a_later_piece_raises():
    client, _ = fake_sarvam(fail_on=2)
    with pytest.raises(SttFailed):
        transcribe(SETTINGS, make_wav(70), "hi", [], client=client)


@pytest.mark.parametrize("audio", [b"not a wav", b""])
def test_non_wav_raises_without_calling_the_service(audio):
    client, calls = fake_sarvam()
    with pytest.raises(SttFailed):
        transcribe(SETTINGS, audio, "hi", [], client=client)
    assert calls == []


def test_missing_transcript_field_raises():
    def handler(request):
        return httpx.Response(200, json={"unexpected": 1})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(SttFailed):
        transcribe(SETTINGS, make_wav(1), "hi", [], client=client)
