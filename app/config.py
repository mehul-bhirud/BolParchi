"""Environment settings. Nothing here is required: every value has a safe default."""

import os
from dataclasses import dataclass
from pathlib import Path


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

    @property
    def hosted_tts(self) -> bool:
        return bool(self.sarvam_api_key)


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _float(name: str, default: float) -> float:
    try:
        return float(_env(name) or default)
    except ValueError:
        return default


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
    )
