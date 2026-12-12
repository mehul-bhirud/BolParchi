import json
from types import SimpleNamespace

import pytest

from app.ocr import OcrFailed, get_reader, provider_name, read_image
from app.ocr import claude as claude_mod
from app.ocr import fixture
from app.ocr import gemini as gemini_mod
from app.ocr.schemas import PACK_SCHEMA, PRESCRIPTION_SCHEMA

PACK = {"brand": "Pan", "strength": "40 mg", "units_per_pack": 30, "expiry": "2027-08"}


def settings(provider="auto", gemini="", claude=""):
    return SimpleNamespace(ocr_provider=provider, gemini_api_key=gemini, anthropic_api_key=claude)


class FakeGemini:
    def __init__(self, text=None, error=None):
        self.calls, self._text, self._error = [], text, error
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        return SimpleNamespace(text=self._text)


class FakeClaude:
    def __init__(self, text=None, error=None):
        self.calls, self._text, self._error = [], text, error
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self._text)])


@pytest.mark.parametrize("provider,gemini,claude,expected", [
    ("auto", "g", "c", "gemini"),
    ("auto", "", "c", "claude"),
    ("auto", "", "", "fixture"),
    ("gemini", "", "c", "gemini"),
    ("claude", "g", "", "claude"),
    ("fixture", "g", "c", "fixture"),
])
def test_provider_choice(provider, gemini, claude, expected):
    assert provider_name(settings(provider, gemini, claude)) == expected


def test_no_keys_reads_fixtures():
    reader = get_reader(settings())
    assert reader is fixture.read


def test_gemini_returns_parsed_json_with_model_schema_and_image():
    fake = FakeGemini(json.dumps(PACK))
    reader = get_reader(settings("gemini", gemini="k"), clients={"gemini": fake})
    assert read_image("pack", b"img-bytes", "image/jpeg", reader=reader) == PACK
    call = fake.calls[0]
    assert call["model"] == gemini_mod.MODEL == "gemini-4-hydrogen"
    config = call["config"]
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema == PACK_SCHEMA
    assert config.thinking_config.thinking_level.value == "LOW"
    image_part = call["contents"][0]
    assert image_part.inline_data.data == b"img-bytes"
    assert image_part.inline_data.mime_type == "image/jpeg"
    assert "never guess" in call["contents"][1].lower()


def test_claude_parses_json_text_with_model_schema_and_image():
    fake = FakeClaude(json.dumps(PACK))
    reader = get_reader(settings("claude", claude="k"), clients={"claude": fake})
    assert read_image("pack", b"img-bytes", "image/png", reader=reader) == PACK
    call = fake.calls[0]
    assert call["model"] == claude_mod.MODEL == "claude-opus-5-5"
    assert call["output_config"] == {"format": {"type": "json_schema", "schema": PACK_SCHEMA}}
    blocks = call["messages"][0]["content"]
    image = next(b for b in blocks if b["type"] == "image")
    assert image["source"]["media_type"] == "image/png"
    assert call["timeout"] > 0


def test_prescription_kind_sends_the_prescription_schema():
    fake = FakeClaude(json.dumps({"medicines": []}))
    reader = get_reader(settings("claude", claude="k"), clients={"claude": fake})
    read_image("prescription", b"x", "image/jpeg", reader=reader)
    assert fake.calls[0]["output_config"]["format"]["schema"] == PRESCRIPTION_SCHEMA


@pytest.mark.parametrize("provider,kind,fake", [
    ("gemini", "pack", FakeGemini(error=RuntimeError("boom"))),
    ("claude", "pack", FakeClaude(error=RuntimeError("boom"))),
    ("gemini", "pack", FakeGemini("not json")),
    ("claude", "pack", FakeClaude("not json")),
    ("gemini", "pack", FakeGemini(json.dumps({"brand": 5}))),
    ("claude", "prescription", FakeClaude(json.dumps({"medicines": "none"}))),
])
def test_provider_errors_and_bad_json_raise_ocr_failed(provider, kind, fake):
    key = "gemini_api_key" if provider == "gemini" else "anthropic_api_key"
    reader = get_reader(SimpleNamespace(ocr_provider=provider, **{key: "k"}), clients={provider: fake})
    with pytest.raises(OcrFailed):
        read_image(kind, b"x", "image/jpeg", reader=reader)


def test_explicit_provider_without_key_fails_clearly():
    with pytest.raises(OcrFailed) as caught:
        get_reader(settings("gemini"))
    assert caught.value.code == "ocr_not_configured"
