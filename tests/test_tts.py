"""Hosted voices (app/tts.py and the audio routes). A fake client stands in for Sarvam: no network."""

import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

EXAMPLE = "Pan 40 ek goli subah khali pet 5 din. Azee 500 ek goli raat khane ke baad 3 din."


class FakeVoice:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def synthesize(self, text, language, speaker, pace):
        self.calls.append((text, language, speaker, pace))
        if self.fail:
            raise RuntimeError("provider down")
        return b"ID3-fake-mp3:" + text.encode("utf-8")


def make_client(tmp_path, key="test-key", fake=None, daily=20000):
    settings = Settings(data_dir=tmp_path, public_base_url="", clinic_name="",
                        sarvam_api_key=key, tts_daily_chars=daily)
    app = create_app(settings, tts_client=fake or FakeVoice())
    return TestClient(app)


def make_card(client, language="hi", private=False):
    items = client.post("/api/parse", json={"text": EXAMPLE}).json()["items"]
    body = {"source_text": EXAMPLE, "items": items, "language": language, "source": "clinician",
            "private": private, "handoff": "link", "confirmed": True}
    r = client.post("/api/cards", json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_config_reports_hosted_voices_only_with_key(tmp_path):
    with make_client(tmp_path) as c:
        assert c.get("/api/config").json()["hosted_tts"] is True
    with make_client(tmp_path / "b", key="") as c:
        assert c.get("/api/config").json()["hosted_tts"] is False


def test_card_lists_audio_for_every_spoken_line(tmp_path):
    with make_client(tmp_path) as c:
        card = c.get(f"/api/cards/{make_card(c)}").json()
        spoken = [card["opening"], card["closing"], card["ui"]["right"], card["ui"]["wrong"]]
        spoken += [line for block in card["sentences"] for line in block["lines"]]
        spoken += [q["question"] for q in card["check"]]
        assert set(spoken) <= set(card["audio"])


def test_no_key_means_no_audio_map_and_503(tmp_path):
    with make_client(tmp_path, key="") as c:
        card_id = make_card(c)
        assert c.get(f"/api/cards/{card_id}").json()["audio"] is None
        r = c.get(f"/api/cards/{card_id}/audio/0")
        assert r.status_code == 503 and r.json()["error"]["code"] == "key_not_set"


def test_audio_is_mp3_built_from_the_stored_card(tmp_path):
    fake = FakeVoice()
    with make_client(tmp_path, fake=fake) as c:
        card = c.get(f"/api/cards/{make_card(c)}").json()
        url = card["audio"][card["opening"]]
        r = c.get(url)
        assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
        assert r.content == b"ID3-fake-mp3:" + card["opening"].encode("utf-8")
        assert fake.calls[0][1] == "hi-IN"


def test_same_line_is_synthesised_once_across_cards(tmp_path):
    fake = FakeVoice()
    with make_client(tmp_path, fake=fake) as c:
        for _ in range(2):
            card = c.get(f"/api/cards/{make_card(c)}").json()
            c.get(card["audio"]["खाली पेट।"])
        assert [call[0] for call in fake.calls].count("खाली पेट।") == 1


def test_audio_index_out_of_range_is_404(tmp_path):
    with make_client(tmp_path) as c:
        assert c.get(f"/api/cards/{make_card(c)}/audio/999").status_code == 404


def test_provider_failure_is_503_so_the_phone_voice_takes_over(tmp_path):
    with make_client(tmp_path, fake=FakeVoice(fail=True)) as c:
        card = c.get(f"/api/cards/{make_card(c)}").json()
        r = c.get(card["audio"][card["opening"]])
        assert r.status_code == 503 and r.json()["error"]["code"] == "tts_unavailable"


def test_daily_budget_stops_new_audio_but_not_cached(tmp_path):
    fake = FakeVoice()
    with make_client(tmp_path, fake=fake, daily=40) as c:
        card = c.get(f"/api/cards/{make_card(c)}").json()
        first = c.get(card["audio"]["खाली पेट।"])
        assert first.status_code == 200
        long_line = card["opening"]
        assert len(long_line) + len("खाली पेट।") > 40
        assert c.get(card["audio"][long_line]).status_code == 503
        assert c.get(card["audio"]["खाली पेट।"]).status_code == 200


def test_private_card_audio_never_contains_names(tmp_path):
    fake = FakeVoice()
    with make_client(tmp_path, fake=fake) as c:
        card = c.get(f"/api/cards/{make_card(c, private=True)}").json()
        for url in set(card["audio"].values()):
            c.get(url)
        spoken = " ".join(call[0] for call in fake.calls)
        assert "Pan" not in spoken and "Azee" not in spoken


@pytest.mark.parametrize("language,code", [("mr", "mr-IN"), ("bn", "bn-IN"), ("en", "en-IN")])
def test_language_codes(tmp_path, language, code):
    fake = FakeVoice()
    with make_client(tmp_path, fake=fake) as c:
        card = c.get(f"/api/cards/{make_card(c, language=language)}").json()
        c.get(card["audio"][card["opening"]])
        assert fake.calls[0][1] == code


class SlowClient:
    """A fake provider that blocks until released, so tests can hold syntheses in flight."""

    def __init__(self):
        self.calls, self.started = [], threading.Semaphore(0)
        self.release = threading.Event()
        self.lock = threading.Lock()

    def synthesize(self, text, language, speaker, pace):
        with self.lock:
            self.calls.append(text)
        self.started.release()
        assert self.release.wait(5)
        return b"mp3:" + text.encode("utf-8")


def make_voice(tmp_path, client, daily=20000):
    from app.store import open_store
    from app.tts import Voice
    settings = Settings(data_dir=tmp_path, public_base_url="", clinic_name="",
                        sarvam_api_key="k", tts_daily_chars=daily)
    return Voice(settings, open_store(data_dir=tmp_path, database_url=""), client=client)


def test_turn_starts_every_line_synthesis_before_any_audio_get(tmp_path):
    from tests.turn_support import Rig
    rig = Rig(tmp_path, sarvam_api_key="k")
    client = SlowClient()
    rig.ctx.voice = make_voice(tmp_path / "v", client)
    rig.seed(stock=10)
    out = rig.turn("what now", role="patient")
    assert len(out["lines"]) >= 2
    # Repeated lines (one tablet, before food) are synthesized once.
    texts = {ln["text"] for ln in out["lines"]}
    for _ in texts:
        assert client.started.acquire(timeout=5)
    assert sorted(client.calls) == sorted(texts)
    client.release.set()


def test_audio_get_joins_a_running_synthesis(tmp_path):
    client = SlowClient()
    voice = make_voice(tmp_path, client)
    voice.prewarm("en", "Take it now.")
    assert client.started.acquire(timeout=5)
    result = []
    getter = threading.Thread(target=lambda: result.append(voice.audio("en", "Take it now.")))
    getter.start()
    time.sleep(0.2)
    client.release.set()
    getter.join(5)
    assert result == [b"mp3:Take it now."] and client.calls == ["Take it now."]


def test_daily_cap_holds_under_parallel_misses(tmp_path):
    from app.tts import VoiceUnavailable
    client = SlowClient()
    client.release.set()
    voice = make_voice(tmp_path, client, daily=25)
    texts = [f"line number {i:02d}!!" for i in range(6)]   # 16 chars each, room for one
    outcomes = []

    def fetch(text):
        try:
            voice.audio("en", text)
            outcomes.append("ok")
        except VoiceUnavailable:
            outcomes.append("capped")

    threads = [threading.Thread(target=fetch, args=(t,)) for t in texts]
    [t.start() for t in threads]
    [t.join(5) for t in threads]
    assert outcomes.count("ok") == 1 and len(client.calls) == 1
