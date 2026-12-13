import hashlib
import json

import pytest

from app.ocr import OcrFailed, fixture, read_image
from app.ocr.schemas import SCHEMAS, errors

FIXTURES = fixture.DEFAULT_DIR
TEST_FIXTURES = fixture.TEST_DIR


def test_fixture_marker_selects_file_and_same_bytes_give_same_result():
    image = b"FIXTURE:prescription_two_meds\nnot a real image"
    first = read_image("prescription", image, "image/jpeg")
    second = read_image("prescription", image, "image/jpeg")
    assert first == second
    assert [m["name"] for m in first["medicines"]] == ["Pan", "Calpol"]


def test_fixture_found_by_image_hash(tmp_path):
    image = b"\xff\xd8 pretend jpeg"
    name = hashlib.sha256(image).hexdigest()
    (tmp_path / f"{name}.json").write_text(json.dumps({"brand": "Pan"}), encoding="utf-8")
    assert fixture.read("pack", image, "image/jpeg", directory=tmp_path) == {"brand": "Pan"}


def test_unknown_image_fails_with_clear_code():
    with pytest.raises(OcrFailed) as caught:
        read_image("pack", b"just some bytes", "image/png")
    assert caught.value.code == "ocr_no_fixture"


def test_marker_cannot_escape_the_fixture_directory():
    with pytest.raises(OcrFailed) as caught:
        read_image("pack", b"FIXTURE:../../README\n", "image/png")
    assert caught.value.code == "ocr_no_fixture"


def test_unknown_kind_is_rejected():
    with pytest.raises(ValueError):
        read_image("receipt", b"FIXTURE:pack_pan_30\n", "image/png")


def test_every_fixture_validates_against_its_schema():
    files = sorted([*FIXTURES.glob("*.json"), *TEST_FIXTURES.glob("*.json")])
    assert len(files) >= 6
    for path in files:
        kind = "prescription" if "prescription" in path.name else "pack"
        assert errors(SCHEMAS[kind], json.loads(path.read_text(encoding="utf-8"))) == [], path.name


def test_demo_samples_ship_inside_the_app_package(monkeypatch, tmp_path):
    """The Docker image holds only app/, so the demo samples must not need tests/."""
    monkeypatch.setattr(fixture, "TEST_DIR", tmp_path / "missing")
    monkeypatch.delenv("OCR_FIXTURE_DIR", raising=False)
    rx = fixture.read("prescription", b"any photo", "image/jpeg", demo_default=True)
    pack = fixture.read("pack", b"any photo", "image/jpeg", demo_default=True)
    assert rx["medicines"] and pack["brand"]
