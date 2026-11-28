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
    # Keyed features are not built in this prototype (docs/DECISIONS.md D1).
    reader_model: bool = False
    hosted_tts: bool = False


def load_settings() -> Settings:
    return Settings(
        data_dir=Path(os.environ.get("DATA_DIR") or "./data"),
        # Render sets RENDER_EXTERNAL_URL for web services; PUBLIC_BASE_URL wins when both are set.
        public_base_url=(os.environ.get("PUBLIC_BASE_URL")
                         or os.environ.get("RENDER_EXTERNAL_URL") or "").rstrip("/"),
        clinic_name=(os.environ.get("CLINIC_NAME") or "").strip(),
        trusted_proxy=(os.environ.get("TRUSTED_PROXY") or "").strip() == "1",
        database_url=(os.environ.get("DATABASE_URL") or "").strip(),
    )
