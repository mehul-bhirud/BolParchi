import base64
import json
from types import SimpleNamespace

import httpx
import pytest

from app.ocr import OcrFailed, get_reader, provider_name, read_image
from app.ocr import fixture
from app.ocr.schemas import PACK_SCHEMA, PRESCRIPTION_SCHEMA

PACK = {"brand": "Pan", "strength": "40 mg", "units_per_pack": 30, "expiry": "2027-08"}


def settings(provider="auto", key="", model="", base_url=""):
    return SimpleNamespace(ocr_provider=provider, openrouter_api_key=key, ocr_model=model,
                           openrouter_base_url=base_url)


def fake_router(content=None, status=200, body=None, raises=None):
    """An httpx client whose transport records requests and answers with a canned reply."""
    seen = []

    def handler(request):
        seen.append(request)
        if raises:
            raise raises
        payload = body if body is not None else {
            "choices": [{"message": {"role": "assistant", "content": content}}]}
        return httpx.Response(status, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


@pytest.mark.parametrize("provider,key,expected", [
    ("auto", "k", "openrouter"),
    ("auto", "", "fixture"),
    ("openrouter", "", "openrouter"),
    ("fixture", "k", "fixture"),
])
def test_provider_choice(provider, key, expected):
    assert provider_name(settings(provider, key)) == expected


def test_no_key_reads_fixtures():
    assert get_reader(settings()) is fixture.read


def test_request_has_model_image_schema_and_key():
    client, seen = fake_router(json.dumps(PACK))
    reader = get_reader(settings("openrouter", "sk-test", model="google/other", base_url="https://or.test/v1/"),
                        client=client)
    assert read_image("pack", b"img-bytes", "image/png", reader=reader) == PACK
    request = seen[0]
    assert str(request.url) == "https://or.test/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-test"
    body = json.loads(request.content)
    assert body["model"] == "google/other"
    assert body["provider"] == {"require_parameters": True}
    assert body["response_format"] == {
        "type": "json_schema", "json_schema": {"name": "pack", "strict": True, "schema": PACK_SCHEMA}}
    parts = body["messages"][0]["content"]
    image = next(p for p in parts if p["type"] == "image_url")
    assert image["image_url"]["url"] == "data:image/png;base64," + base64.b64encode(b"img-bytes").decode()
    assert "never guess" in next(p for p in parts if p["type"] == "text")["text"].lower()


def test_default_model_and_prescription_schema():
    client, seen = fake_router(json.dumps({"medicines": []}))
    reader = get_reader(settings("auto", "k"), client=client)
    read_image("prescription", b"x", "image/jpeg", reader=reader)
    body = json.loads(seen[0].content)
    assert body["model"] == "google/gemini-4-hydrogen"
    assert body["response_format"]["json_schema"]["schema"] == PRESCRIPTION_SCHEMA
    assert str(seen[0].url) == "https://openrouter.ai/api/v1/chat/completions"


@pytest.mark.parametrize("kind,kwargs", [
    ("pack", {"raises": httpx.ConnectError("down")}),
    ("pack", {"status": 429, "body": {"error": {"code": 429, "message": "slow down"}}}),
    ("pack", {"body": {"error": {"code": 502, "message": "provider"}}}),
    ("pack", {"body": {"choices": [{"message": {"content": "{}"}, "error": {"code": 502, "message": "x"}}]}}),
    ("pack", {"content": "not json"}),
    ("pack", {"content": json.dumps({"brand": 5})}),
    ("prescription", {"content": json.dumps({"medicines": "none"})}),
])
def test_failures_raise_ocr_failed(kind, kwargs):
    client, _ = fake_router(**kwargs)
    reader = get_reader(settings("openrouter", "k"), client=client)
    with pytest.raises(OcrFailed):
        read_image(kind, b"x", "image/jpeg", reader=reader)


def test_explicit_provider_without_key_fails_clearly():
    with pytest.raises(OcrFailed) as caught:
        get_reader(settings("openrouter"))
    assert caught.value.code == "ocr_not_configured"
