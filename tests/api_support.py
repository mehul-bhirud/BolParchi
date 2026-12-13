"""Helpers for /api/v2 tests: contract validation, fake network clients and a client with devices."""
import io
import json
import re
import wave

import httpx
import yaml
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from app.config import Settings
from app.main import create_app
from tests.conftest import REPO_ROOT
from tests.turn_support import MovableClock

_SPEC = yaml.safe_load((REPO_ROOT / "docs" / "api" / "openapi.yaml").read_text(encoding="utf-8"))


def check_schema(name, instance):
    """Validate `instance` against a schema of docs/api/openapi.yaml; raises on a mismatch."""
    Draft202012Validator({"$ref": f"#/components/schemas/{name}",
                          "components": _SPEC["components"]}).validate(instance)


def check_response(method, path, status, body):
    """Validate a response body against the openapi schema of that route and status."""
    path = path.split("?")[0]
    for template, ops in _SPEC["paths"].items():
        if re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", template), path):
            response = ops[method.lower()]["responses"].get(str(status))
            break
    else:
        raise AssertionError(f"{path} is not in openapi.yaml")
    assert response is not None, f"{method} {path} has no {status} response in openapi.yaml"
    if "$ref" in response:
        response = _SPEC["components"]["responses"][response["$ref"].rsplit("/", 1)[1]]
    schema = ((response.get("content") or {}).get("application/json") or {}).get("schema")
    if schema is not None:
        Draft202012Validator({**schema, "components": _SPEC["components"]}).validate(body)


def wav_bytes(seconds=1, rate=8000):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * rate * seconds)
    return out.getvalue()


class FakeTts:
    def __init__(self):
        self.calls = []

    def synthesize(self, text, language, speaker, pace):
        self.calls.append(text)
        return b"MP3:" + text.encode()


class FakeStt:
    """An httpx client that answers every transcription call from a script (or fails)."""

    def __init__(self, transcripts=(), status=200, reject_unknown=False):
        self.transcripts, self.status, self.seen = list(transcripts), status, []
        self.reject_unknown = reject_unknown
        self.client = httpx.Client(transport=httpx.MockTransport(self._handle))

    def _handle(self, request):
        self.seen.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": "x"})
        if self.reject_unknown and b'name="language_code"\r\n\r\nunknown' in request.content:
            return httpx.Response(400, json={"error": "unsupported"})
        item = self.transcripts.pop(0) if self.transcripts else ""
        # A dict entry carries Sarvam's detected language_code and language_probability too.
        return httpx.Response(200, json=item if isinstance(item, dict) else {"transcript": item})


class FakePush:
    """An httpx client for the Expo push service that records messages and returns tickets."""

    def __init__(self, dead=()):
        self.messages, self.dead = [], set(dead)
        self.client = httpx.Client(transport=httpx.MockTransport(self._handle))

    def _handle(self, request):
        batch = json.loads(request.content)
        self.messages.extend(batch)
        data = [{"status": "error", "message": "gone", "details": {"error": "DeviceNotRegistered"}}
                if m["to"] in self.dead else {"status": "ok", "id": f"t{n}"} for n, m in enumerate(batch)]
        return httpx.Response(200, json={"data": data})


class Api:
    """A running app with a movable clock and helpers to register devices and call routes."""

    def __init__(self, tmp_path, **settings):
        self.clock = MovableClock(__import__("tests.turn_support", fromlist=["DAY"]).DAY)
        self.tts, self.stt, self.push = FakeTts(), FakeStt(), FakePush()
        self.settings = Settings(data_dir=tmp_path, public_base_url="", clinic_name="", **settings)
        self.app = create_app(self.settings, tts_client=self.tts, clock=self.clock,
                              stt_client=self.stt.client, push_client=self.push.client)
        self.client = TestClient(self.app)
        self.tokens = {}

    @property
    def store(self):
        return self.app.state.store

    def register(self, name, role="patient", language="en"):
        r = self.client.post("/api/v2/register", json={"role": role, "language": language})
        assert r.status_code == 201, r.text
        self.tokens[name] = r.json()["token"]
        return r.json()

    def headers(self, name):
        return {"Authorization": f"Bearer {self.tokens[name]}"}

    def call(self, name, method, path, **kw):
        return self.client.request(method, f"/api/v2{path}", headers=self.headers(name) if name else None, **kw)

    def turn(self, name, text=None, event="press", pending_id=None, audio=None, image=None, mime="image/jpeg",
             images=()):
        context = {"event": event, **({"pending_id": pending_id} if pending_id else {})}
        data = {"context": json.dumps(context), **({"transcript": text} if text is not None else {})}
        files = []
        if audio is not None:
            files.append(("audio", ("speech.wav", audio, "audio/wav")))
        if image is not None:
            files.append(("image", ("photo.jpg", image, mime)))
        files += [("images", (f"photo{n}.jpg", data, mime)) for n, data in enumerate(images)]
        return self.call(name, "POST", "/turn", data=data, files=files or None)

    def pair(self, patient="patient", guardian="guardian"):
        code = self.call(patient, "POST", "/pairing-codes").json()["code"]
        return self.call(guardian, "POST", "/pair", json={"code": code})
