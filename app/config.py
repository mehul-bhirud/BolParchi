"""Environment settings. Nothing here is required: every value has a safe default."""

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
OCR_CHOICES = ("auto", "openrouter", "fixture")


class Clock:
    """Aware UTC now. Tests and scenarios replace it to control time."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    public_base_url: str
    clinic_name: str
    # Behind a hosting proxy, read the client address from X-Forwarded-For.
    trusted_proxy: bool = False
    # Postgres connection string. Empty means SQLite in data_dir.
    database_url: str = ""
    # Hosted Indian voices (Sarvam). Empty key = phone voices only, exactly as before.
    sarvam_api_key: str = ""
    tts_speaker: str = "priya"
    tts_pace: float = 0.85
    # Most characters sent for new audio per day, to protect the free credit. Cached lines cost nothing.
    tts_daily_chars: int = 20000
    reader_model: bool = False
    # One OpenRouter key serves the agent and image reading; models are picked by name.
    openrouter_api_key: str = ""
    openrouter_base_url: str = DEFAULT_BASE_URL
    agent_model: str = "anthropic/claude-haiku-5.5"
    ocr_model: str = "google/gemini-4-hydrogen"
    ocr_choice: str = "auto"
    # Demo only: unknown photos read as a sample prescription or pack when no fixture matches.
    ocr_fixture_default: bool = False
    sweep_secret: str = ""
    run_sweeper: bool = False
    sweep_interval_s: int = 300
    missed_alert_threshold: int = 2
    low_stock_days: int = 3
    # On Vercel nothing may run after the response, so the urgent push stays inline.
    on_vercel: bool = False
    # Reply in the language the patient speaks, switching only past a stability guard.
    auto_language: bool = True

    @property
    def hosted_tts(self) -> bool:
        return bool(self.sarvam_api_key)

    @property
    def router(self) -> str:
        """llm when a key is set, else the keyword rules router."""
        return "llm" if self.openrouter_api_key else "rules"

    @property
    def stt_mode(self) -> str:
        return "sarvam" if self.sarvam_api_key else "device"

    @property
    def ocr_unavailable(self) -> bool:
        """True when openrouter was asked for explicitly but no key is set."""
        return self.ocr_choice == "openrouter" and not self.openrouter_api_key

    @property
    def ocr_provider(self) -> str:
        """The provider in use: openrouter only with a key, else fixture."""
        return "openrouter" if self.openrouter_api_key and self.ocr_choice != "fixture" else "fixture"

    @property
    def push_enabled(self) -> bool:
        return True


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _float(name: str, default: float) -> float:
    try:
        return float(_env(name) or default)
    except ValueError:
        return default


def _int(name: str, default: int, minimum: int = 0) -> int:
    try:
        value = int(_env(name) or default)
    except ValueError:
        return default
    return value if value >= minimum else default


def load_settings() -> Settings:
    on_vercel = bool(_env("VERCEL"))
    # Platform addresses, used for QR links unless PUBLIC_BASE_URL is set.
    platform_url = _env("RENDER_EXTERNAL_URL")
    if not platform_url and _env("VERCEL_PROJECT_PRODUCTION_URL"):
        platform_url = "https://" + _env("VERCEL_PROJECT_PRODUCTION_URL")
    return Settings(
        # Vercel functions can only write under /tmp; with a database set, nothing is written there.
        data_dir=Path(_env("DATA_DIR") or ("/tmp/bolparchi" if on_vercel else "./data")),
        public_base_url=(_env("PUBLIC_BASE_URL") or platform_url).rstrip("/"),
        clinic_name=_env("CLINIC_NAME"),
        trusted_proxy=_env("TRUSTED_PROXY") == "1" or on_vercel,
        # The Neon integration on Vercel names it POSTGRES_URL or DATABASE_URL.
        database_url=_env("DATABASE_URL") or _env("POSTGRES_URL"),
        sarvam_api_key=_env("SARVAM_API_KEY"),
        tts_speaker=_env("TTS_SPEAKER") or "priya",
        tts_pace=min(1.2, max(0.6, _float("TTS_PACE", 0.85))),
        tts_daily_chars=int(_float("TTS_DAILY_CHARS", 20000)),
        openrouter_api_key=_env("OPENROUTER_API_KEY"),
        openrouter_base_url=_env("OPENROUTER_BASE_URL") or DEFAULT_BASE_URL,
        agent_model=_env("AGENT_MODEL") or "anthropic/claude-haiku-5.5",
        ocr_model=_env("OCR_MODEL") or "google/gemini-4-hydrogen",
        ocr_choice=_env("OCR_PROVIDER").lower() if _env("OCR_PROVIDER").lower() in OCR_CHOICES else "auto",
        ocr_fixture_default=_env("OCR_FIXTURE_DEFAULT").lower() in ("1", "true", "yes"),
        sweep_secret=_env("SWEEP_SECRET"),
        run_sweeper=_env("RUN_SWEEPER") == "1",
        sweep_interval_s=_int("SWEEP_INTERVAL_S", 300, 1),
        missed_alert_threshold=_int("MISSED_ALERT_THRESHOLD", 2, 1),
        low_stock_days=_int("LOW_STOCK_DAYS", 3, 1),
        on_vercel=on_vercel,
        auto_language=_env("AUTO_LANGUAGE").lower() not in ("0", "false", "no"),
    )
