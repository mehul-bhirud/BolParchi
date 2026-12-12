"""Image reading behind one call: read_image(kind, image_bytes, mime) -> dict.

The provider is chosen from settings: Gemini, Claude or canned fixtures.
"""

import os
from types import SimpleNamespace

from app.ocr import fixture
from app.ocr.errors import OcrFailed
from app.ocr.schemas import SCHEMAS

__all__ = ["OcrFailed", "get_reader", "read_image", "provider_name"]

PROVIDERS = ("gemini", "claude", "fixture")


def _env_settings():
    env = os.environ.get
    return SimpleNamespace(
        ocr_provider=(env("OCR_PROVIDER") or "auto").strip().lower(),
        gemini_api_key=(env("GEMINI_API_KEY") or "").strip(),
        anthropic_api_key=(env("ANTHROPIC_API_KEY") or "").strip(),
    )


def provider_name(settings) -> str:
    """The provider the settings select: an explicit one, else the first with a key."""
    choice = (getattr(settings, "ocr_provider", "auto") or "auto").strip().lower()
    if choice in PROVIDERS:
        return choice
    if getattr(settings, "gemini_api_key", ""):
        return "gemini"
    if getattr(settings, "anthropic_api_key", ""):
        return "claude"
    return "fixture"


def get_reader(settings=None, clients: dict | None = None):
    """Return a callable (kind, image_bytes, mime) -> dict. `clients` injects SDK clients for tests."""
    settings = settings or _env_settings()
    clients = clients or {}
    name = provider_name(settings)
    if name == "gemini":
        from app.ocr.gemini import GeminiReader

        return GeminiReader(getattr(settings, "gemini_api_key", ""), client=clients.get("gemini"))
    if name == "claude":
        from app.ocr.claude import ClaudeReader

        return ClaudeReader(getattr(settings, "anthropic_api_key", ""), client=clients.get("claude"))
    return fixture.read


def read_image(kind: str, image_bytes: bytes, mime: str, reader=None) -> dict:
    """Read a prescription or pack photo. Unknown kinds raise ValueError."""
    if kind not in SCHEMAS:
        raise ValueError(f"unknown image kind: {kind!r}")
    return (reader or get_reader())(kind, image_bytes, mime)
