"""Image reading behind one call: read_image(kind, image_bytes, mime) -> dict.

The provider is chosen from settings: OpenRouter or canned fixtures.
"""

import functools
import os
from types import SimpleNamespace

from app.ocr import fixture
from app.ocr.errors import OcrFailed
from app.ocr.schemas import SCHEMAS

__all__ = ["OcrFailed", "get_reader", "read_image", "provider_name"]

PROVIDERS = ("openrouter", "fixture")


def _env_settings():
    env = os.environ.get
    return SimpleNamespace(
        ocr_provider=(env("OCR_PROVIDER") or "auto").strip().lower(),
        openrouter_api_key=(env("OPENROUTER_API_KEY") or "").strip(),
        ocr_model=(env("OCR_MODEL") or "").strip(),
        ocr_fixture_default=(env("OCR_FIXTURE_DEFAULT") or "").strip().lower() in ("1", "true", "yes"),
        openrouter_base_url=(env("OPENROUTER_BASE_URL") or "").strip(),
    )


def provider_name(settings) -> str:
    """The provider the settings select: an explicit one, else openrouter when a key is set."""
    choice = (getattr(settings, "ocr_provider", "auto") or "auto").strip().lower()
    if choice in PROVIDERS:
        return choice
    return "openrouter" if getattr(settings, "openrouter_api_key", "") else "fixture"


def get_reader(settings=None, client=None):
    """Return a callable (kind, image_bytes, mime) -> dict. `client` injects an httpx client for tests."""
    settings = settings or _env_settings()
    if provider_name(settings) == "openrouter":
        from app.ocr.openrouter import DEFAULT_MODEL, OpenRouterReader
        from app.openrouter import DEFAULT_BASE_URL

        return OpenRouterReader(
            getattr(settings, "openrouter_api_key", ""),
            model=getattr(settings, "ocr_model", "") or DEFAULT_MODEL,
            base_url=getattr(settings, "openrouter_base_url", "") or DEFAULT_BASE_URL,
            client=client)
    if getattr(settings, "ocr_fixture_default", False):
        return functools.partial(fixture.read, demo_default=True)
    return fixture.read


def read_image(kind: str, image_bytes: bytes, mime: str, reader=None) -> dict:
    """Read a prescription or pack photo. Unknown kinds raise ValueError."""
    if kind not in SCHEMAS:
        raise ValueError(f"unknown image kind: {kind!r}")
    return (reader or get_reader())(kind, image_bytes, mime)
