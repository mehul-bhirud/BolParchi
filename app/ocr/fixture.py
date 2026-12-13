"""Canned OCR results for tests and key free demos.

An image is found by its SHA 256 (<hash>.json) or by a `FIXTURE:<name>` first line (<name>.json).
The demo samples ship in app/fixtures/ocr so the Docker image has them.
"""

import hashlib
import json
import os
import re
from pathlib import Path

from app.ocr.errors import OcrFailed

MARKER = b"FIXTURE:"
_NAME = re.compile(r"^[A-Za-z0-9_-]+$")
DEFAULT_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "ocr"
TEST_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "ocr"


def fixture_dirs() -> list:
    """Folders searched in order: the one in OCR_FIXTURE_DIR, else the bundled demos then the test ones."""
    env = os.environ.get("OCR_FIXTURE_DIR")
    return [Path(env)] if env else [DEFAULT_DIR, TEST_DIR]


def _marker_name(image_bytes: bytes):
    if not image_bytes.startswith(MARKER):
        return None
    first_line = image_bytes[len(MARKER):].split(b"\n", 1)[0].strip()
    name = first_line.decode("ascii", "ignore")
    return name if _NAME.match(name) else None


def read(kind: str, image_bytes: bytes, mime: str, directory: Path | None = None,
         demo_default: bool = False) -> dict:
    """Return the canned result for this image, or raise OcrFailed('ocr_no_fixture').

    With demo_default, an unknown image reads as the sample prescription or pack."""
    roots = [directory] if directory else fixture_dirs()
    stems = [hashlib.sha256(image_bytes).hexdigest()]
    name = _marker_name(image_bytes)
    if name:
        stems.append(name)
    for root in roots:
        for stem in stems:
            path = root / f"{stem}.json"
            if path.is_file():
                return json.loads(path.read_text(encoding="utf-8"))
    for root in roots:
        demo = root / f"demo_{kind}.json"
        if demo_default and demo.is_file():
            return json.loads(demo.read_text(encoding="utf-8"))
    raise OcrFailed("ocr_no_fixture", "no fixture matches this image")
