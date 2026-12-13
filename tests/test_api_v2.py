"""The /api/v2 routes through the real app, with fake STT, voice and push clients."""
import pytest

from tests.api_support import Api, check_schema, wav_bytes
from tests.turn_support import pill


@pytest.fixture
def api(tmp_path):
    a = Api(tmp_path)
    a.register("patient")
    return a


def test_patient_register_then_me_matches_the_contract(api):
    r = api.call("patient", "GET", "/me")
    assert r.status_code == 200
    check_schema("Me", r.json())
    body = r.json()
    assert body["device"]["role"] == "patient" and body["patient"]["slot_times"]["night"] == "21:00"
    assert body["patient"]["active_slots"] == [] and body["state_version"] == 0


def test_register_rejects_bad_input_and_is_rate_limited(api):
    assert api.client.post("/api/v2/register", json={"role": "doctor", "language": "en"}).status_code == 422
    assert api.client.post("/api/v2/register", json={"role": "patient", "language": "en", "x": 1}).status_code == 422
    codes = [api.client.post("/api/v2/register", json={"role": "guardian", "language": "hi"}).status_code
             for _ in range(12)]
    assert 429 in codes


def test_guardian_pairs_once_and_a_reused_code_fails(api):
    g = api.register("guardian", "guardian", "hi")
    assert g["patient_id"] is None
    assert api.call("guardian", "GET", "/me").json()["patient"] is None
    paired = api.pair()
    assert paired.status_code == 200
    check_schema("Me", paired.json())
    assert paired.json()["patient"]["id"] == api.call("patient", "GET", "/me").json()["patient"]["id"]
    code = api.call("patient", "POST", "/pairing-codes").json()["code"]
    api.register("second", "guardian")
    assert api.call("second", "POST", "/pair", json={"code": code}).status_code == 200
    r = api.call("guardian", "POST", "/pair", json={"code": code})
    assert r.status_code == 404 and r.json()["error"]["code"] == "code_invalid"
    check_schema("Error", r.json())


def test_auth_and_roles(api):
    api.register("guardian", "guardian")
    assert api.call(None, "GET", "/me").status_code == 401
    assert api.client.get("/api/v2/me", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert api.call("guardian", "POST", "/pairing-codes").status_code == 403
    assert api.call("patient", "POST", "/pair", json={"code": "123456"}).status_code == 403
    assert api.call("guardian", "POST", "/turn", data={"context": '{"event": "press"}', "transcript": "help"}
                    ).status_code == 403
    assert api.call("guardian", "GET", "/today").json()["error"]["code"] == "not_paired"


def test_turn_with_a_transcript_returns_the_contract_shape(api):
    api.store.save_medicines(api.store.list_patients()[0]["id"],
                             [{"item": pill(), "schedulable": True, "source": "voice"}],
                             api.clock.now().date())
    r = api.turn("patient", "which medicine now")
    assert r.status_code == 200, r.text
    check_schema("TurnResponse", r.json())
    body = r.json()
    assert body["debug"]["router"] == "rules" and body["debug"]["stt"] == "device"
    assert all("audio_url" not in line for line in body["lines"])


def test_turn_needs_some_input_unless_the_app_just_opened(api):
    assert api.turn("patient").status_code == 422
    r = api.turn("patient", event="app_open")
    assert r.status_code == 200 and r.json()["lines"] == []
    assert api.call("patient", "POST", "/turn", data={"context": "not json", "transcript": "help"}).status_code == 422
    assert api.call("patient", "POST", "/turn", data={"transcript": "help"}).status_code == 422


def test_oversize_uploads_get_413(api):
    big_image = b"\0" * (8 * 1024 * 1024 + 1)
    r = api.turn("patient", image=big_image, event="image")
    assert r.status_code == 413 and r.json()["error"]["code"] == "too_large"
    assert api.turn("patient", audio=b"\0" * (6 * 1024 * 1024 + 1)).status_code == 413
    assert api.turn("patient", image=b"x", mime="text/plain", event="image").status_code == 422


def test_more_than_six_images_or_a_bad_type_is_a_422_and_six_are_accepted(api):
    jpeg = b"FIXTURE:pack_pan_30\n"
    assert api.turn("patient", event="image", images=[jpeg] * 6).status_code == 200
    r = api.turn("patient", event="image", image=jpeg, images=[jpeg] * 6)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"
    assert api.turn("patient", event="image", images=[jpeg], mime="text/plain").status_code == 422


def test_a_patient_reads_its_own_alerts(api):
    assert api.call("patient", "GET", "/alerts").json() == {"alerts": []}
    api.turn("patient", "mujhe madad chahiye")
    alerts = api.call("patient", "GET", "/alerts").json()["alerts"]
    assert [a["kind"] for a in alerts] == ["need_help"]
    check_schema("Alert", alerts[0])


def test_sarvam_transcript_is_used_and_falls_back_to_the_device_text(tmp_path):
    api = Api(tmp_path, sarvam_api_key="k")
    api.register("patient")
    api.stt.transcripts = ["help"]
    r = api.turn("patient", "ignored device text", audio=wav_bytes())
    assert r.json()["debug"]["stt"] == "sarvam" and r.json()["debug"]["reply_ids"] == ["help"]
    api.stt.status = 500
    r = api.turn("patient", "help", audio=wav_bytes())
    assert r.json()["debug"]["stt"] == "device"
    r = api.turn("patient", None, audio=wav_bytes())
    assert r.status_code == 502 and r.json()["error"]["code"] == "provider_failed"


def test_audio_route_serves_only_lines_the_server_wrote(tmp_path):
    api = Api(tmp_path, sarvam_api_key="k")
    api.register("patient")
    line = api.turn("patient", "help").json()["lines"][0]
    assert line["audio_url"] == f"/api/v2/audio/{line['key']}"
    r = api.client.get(line["audio_url"], headers=api.headers("patient"))
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
    assert r.content == b"MP3:" + line["text"].encode() and len(api.tts.calls) == 1
    api.client.get(line["audio_url"], headers=api.headers("patient"))
    assert len(api.tts.calls) == 1
    assert api.call("patient", "GET", f"/audio/{'ab' * 32}").json()["error"]["code"] == "not_found"
    assert api.call("patient", "GET", "/audio/hello").status_code == 404
    assert api.client.get(line["audio_url"]).status_code == 401


def test_audio_route_without_a_tts_key(api):
    line = api.turn("patient", "help").json()["lines"][0]
    r = api.call("patient", "GET", f"/audio/{line['key']}")
    assert r.status_code == 404 and r.json()["error"]["code"] == "key_not_set"


def test_today_and_medicines(api):
    pid = api.store.list_patients()[0]["id"]
    med = api.store.save_medicines(pid, [{"item": pill("Pan", slots=("morning", "night")), "schedulable": True,
                                          "source": "voice"}], api.clock.now().date())[0]
    api.store.stock_change(med["id"], 10, "seed", api.clock.now())
    r = api.call("patient", "GET", "/today")
    check_schema("Today", r.json())
    slots = {s["slot"]: s for s in r.json()["slots"]}
    assert len(slots) == 4 and slots["morning"]["doses"][0]["name"] == "Pan"
    assert slots["afternoon"]["state"] == "empty" and slots["morning"]["state"] == "due"
    assert api.call("patient", "GET", "/today?date=2026-12-06").json()["slots"][0]["doses"][0]["state"] == "upcoming"
    r = api.call("patient", "GET", "/medicines")
    assert r.status_code == 200
    check_schema("Medicine", r.json()["medicines"][0])
    assert r.json()["medicines"][0]["units"] == 10 and r.json()["medicines"][0]["days_left"] == 5
    assert r.json()["medicines"][0]["stock_added"] is True
    assert api.call("patient", "GET", "/me").json()["patient"]["active_slots"] == ["morning", "night"]


def test_medicine_list_has_no_day_count_until_stock_is_added(api):
    pid = api.store.list_patients()[0]["id"]
    med = api.store.save_medicines(pid, [{"item": pill("Pan"), "schedulable": True, "source": "voice"}],
                                   api.clock.now().date())[0]
    api.store.stock_change(med["id"], 0, "saved", api.clock.now())
    row = api.call("patient", "GET", "/medicines").json()["medicines"][0]
    assert row["stock_added"] is False and row["days_left"] is None and row["units"] == 0
    api.store.stock_change(med["id"], 10, "pack", api.clock.now())
    row = api.call("patient", "GET", "/medicines").json()["medicines"][0]
    assert row["stock_added"] is True and isinstance(row["days_left"], int)


def test_patient_and_device_updates(api):
    api.register("guardian", "guardian")
    api.pair()
    times = {"morning": "07:30", "afternoon": "13:00", "evening": "18:00", "night": "22:00"}
    r = api.call("guardian", "PATCH", "/patient", json={"slot_times": times, "language": "hi"})
    assert r.status_code == 200 and r.json()["slot_times"]["morning"] == "07:30"
    check_schema("Patient", r.json())
    assert api.call("patient", "GET", "/me").json()["state_version"] == 1
    bad = {**times, "night": "25:00"}
    assert api.call("patient", "PATCH", "/patient", json={"slot_times": bad}).status_code == 422
    assert api.call("patient", "PATCH", "/patient", json={}).status_code == 422
    r = api.call("patient", "PATCH", "/device", json={"push_token": "ExponentPushToken[abc]"})
    check_schema("Device", r.json())
    assert r.json()["has_push_token"] is True
    assert api.call("patient", "PATCH", "/device", json={"push_token": None}).json()["has_push_token"] is False


def test_alerts_list_since(api):
    api.register("guardian", "guardian")
    api.pair()
    assert api.call("guardian", "GET", "/alerts").json() == {"alerts": []}
    api.turn("patient", "mujhe madad chahiye")
    alerts = api.call("guardian", "GET", "/alerts").json()["alerts"]
    assert [a["kind"] for a in alerts] == ["need_help"]
    check_schema("Alert", alerts[0])
    assert api.call("guardian", "GET", "/alerts", params={"since": alerts[0]["created_at"]}).json() == {"alerts": []}
    assert api.call("guardian", "GET", "/alerts?since=yesterday").status_code == 422


def test_config_in_no_key_mode(api):
    r = api.client.get("/api/v2/config")
    check_schema("Config", r.json())
    body = r.json()
    assert sorted(body.pop("languages")) == ["bn", "en", "hi", "mr"]
    assert body == {"router": "rules", "stt": "device", "ocr": "fixture", "tts": "device", "push": True,
                    "api_version": "2.0.0"}


def _multipart(parts, boundary="bnd"):
    out = b""
    for name, data in parts:
        out += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="f.bin"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n").encode() + data + b"\r\n"
    return out + f"--{boundary}--\r\n".encode()


def _chunks(total, size=1024 * 1024):
    """A valid multipart body (one big file part) sent as a stream with no Content-Length."""
    def gen():
        yield _multipart([("audio", b"")])[:-len(b"\r\n--bnd--\r\n")]
        for _ in range(total // size):
            yield b"\0" * size
        yield b"\r\n--bnd--\r\n"
    return gen()


def test_chunked_turn_upload_is_capped_while_streaming(api):
    headers = {**api.headers("patient"), "Content-Type": "multipart/form-data; boundary=bnd"}
    r = api.client.post("/api/v2/turn", headers=headers, content=_chunks(45 * 1024 * 1024))
    assert r.status_code == 413 and r.json()["error"]["code"] == "too_large"


def test_turn_checks_the_token_before_reading_the_body(api):
    headers = {"Content-Type": "multipart/form-data; boundary=bnd"}
    r = api.client.post("/api/v2/turn", headers=headers, content=_chunks(45 * 1024 * 1024))
    assert r.status_code == 401


def test_turn_accepts_at_most_eight_files(api):
    headers = {**api.headers("patient"), "Content-Type": "multipart/form-data; boundary=bnd"}
    r = api.client.post("/api/v2/turn", headers=headers, content=_multipart([("extra", b"x")] * 9))
    assert r.status_code == 400


def test_one_turn_looks_the_device_up_once(api):
    store, calls = api.store, []
    original = store.device_by_token_hash
    store.device_by_token_hash = lambda h: calls.append(h) or original(h)
    assert api.turn("patient", "what now").status_code == 200
    assert len(calls) == 1


def test_urgent_turn_pushes_to_the_paired_guardian_after_the_reply(api):
    api.register("guardian", "guardian")
    api.pair()
    api.call("guardian", "PATCH", "/device", json={"push_token": "ExponentPushToken[abc]"})
    assert api.turn("patient", "I feel sick").status_code == 200
    assert len(api.push.messages) == 1


def _two_slot_medicine(api, name="Pan", **kw):
    pid = api.call("patient", "GET", "/me").json()["patient"]["id"]
    return api.store.save_medicines(pid, [{"item": pill(name, slots=("morning", "night"), **kw),
                                           "schedulable": True, "source": "voice"}], api.clock.now().date())[0]


def test_medicine_times_patch_validates_slot_time_and_who_may_call(api):
    api.register("guardian", "guardian")
    api.register("other", "patient")
    api.register("stranger", "guardian")
    api.pair()
    api.pair("other", "stranger")
    med = _two_slot_medicine(api)
    url = f"/medicines/{med['id']}"
    assert api.call("patient", "GET", "/medicines").json()["medicines"][0]["times"] == {}
    before = api.call("patient", "GET", "/me").json()["state_version"]
    r = api.call("guardian", "PATCH", url, json={"times": {"morning": "08:30"}})
    assert r.status_code == 200 and r.json()["times"] == {"morning": "08:30"}
    check_schema("Medicine", r.json())
    assert api.call("patient", "GET", "/me").json()["state_version"] > before
    r = api.call("patient", "PATCH", url, json={"times": {"night": "22:15"}})
    assert r.json()["times"] == {"morning": "08:30", "night": "22:15"}
    assert api.call("patient", "GET", "/medicines").json()["medicines"][0]["times"] == r.json()["times"]
    assert "times" not in r.json()["item"]
    r = api.call("patient", "PATCH", url, json={"times": {"morning": None}})
    assert r.status_code == 200 and r.json()["times"] == {"night": "22:15"}
    for bad in ({"times": {"afternoon": "13:00"}}, {"times": {"morning": "25:00"}}, {"times": {"morning": "8:30"}},
                {"times": {"noon": "12:00"}}, {"times": {}}, {}, {"times": {"morning": "08:30"}, "x": 1}):
        assert api.call("patient", "PATCH", url, json=bad).status_code == 422, bad
    assert api.call(None, "PATCH", url, json={"times": {"morning": "08:30"}}).status_code == 401
    assert api.call("stranger", "PATCH", url, json={"times": {"morning": "08:30"}}).status_code == 404
    assert api.call("patient", "PATCH", "/medicines/nope", json={"times": {"morning": "08:30"}}).status_code == 404


def test_today_marks_the_next_slot_and_shows_a_dose_time_only_when_set(api):
    med = _two_slot_medicine(api, strength="40 mg")
    api.store.set_medicine_times(med["id"], {"morning": "09:30"})
    slots = {s["slot"]: s for s in api.call("patient", "GET", "/today").json()["slots"]}
    check_schema("Today", api.call("patient", "GET", "/today").json())
    assert [s["slot"] for s in slots.values() if s["next"]] == ["morning"]
    assert slots["morning"]["time"] == "08:00" and slots["morning"]["state"] == "upcoming"
    morning, night = slots["morning"]["doses"][0], slots["night"]["doses"][0]
    assert (morning["time"], morning["strength"], morning["state"]) == ("09:30", "40 mg", "upcoming")
    assert (night["time"], night["state"]) == (None, "upcoming")
    dose = api.store.list_doses(med["patient_id"], api.clock.now().date(), api.clock.now().date())[0]
    api.store.set_dose_status(dose["id"], "taken", api.clock.now(), "voice")
    again = {s["slot"]: s for s in api.call("patient", "GET", "/today").json()["slots"]}
    assert [s["slot"] for s in again.values() if s["next"]] == ["night"]
    assert again["morning"]["doses"][0]["state"] == "done"
    other = api.call("patient", "GET", "/today?date=2026-12-06").json()["slots"]
    assert not any(s["next"] for s in other)
