"""Settings read from the environment (app/config.py)."""

from pathlib import Path

from datetime import timezone

from app.config import Clock, load_settings

VARS = ("DATA_DIR", "PUBLIC_BASE_URL", "RENDER_EXTERNAL_URL", "VERCEL",
        "VERCEL_PROJECT_PRODUCTION_URL", "DATABASE_URL", "POSTGRES_URL", "TRUSTED_PROXY",
        "OPENROUTER_API_KEY", "OPENROUTER_BASE_URL", "AGENT_MODEL", "OCR_MODEL", "OCR_PROVIDER",
        "SARVAM_API_KEY", "SWEEP_SECRET", "RUN_SWEEPER", "SWEEP_INTERVAL_S",
        "MISSED_ALERT_THRESHOLD", "LOW_STOCK_DAYS")


def clean(monkeypatch):
    for name in VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults(monkeypatch):
    clean(monkeypatch)
    s = load_settings()
    assert s.data_dir == Path("./data") and s.public_base_url == "" and s.database_url == ""


def test_vercel_uses_tmp_and_production_url(monkeypatch):
    clean(monkeypatch)
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "bolparchi.vercel.app")
    s = load_settings()
    assert str(s.data_dir).replace("\\", "/").startswith("/tmp")
    assert s.public_base_url == "https://bolparchi.vercel.app"
    assert s.trusted_proxy is True


def test_postgres_url_accepted_when_database_url_missing(monkeypatch):
    clean(monkeypatch)
    monkeypatch.setenv("POSTGRES_URL", "postgresql://u:p@h/db")
    assert load_settings().database_url == "postgresql://u:p@h/db"


def test_explicit_values_win(monkeypatch):
    clean(monkeypatch)
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "x.vercel.app")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://bolparchi.in/")
    monkeypatch.setenv("DATA_DIR", "/srv/data")
    s = load_settings()
    assert s.public_base_url == "https://bolparchi.in" and s.data_dir == Path("/srv/data")


def test_v2_defaults_run_in_no_key_mode(monkeypatch):
    clean(monkeypatch)
    s = load_settings()
    assert (s.router, s.stt_mode, s.ocr_provider, s.hosted_tts) == ("rules", "device", "fixture", False)
    assert s.push_enabled is True and s.ocr_unavailable is False
    assert s.agent_model == "anthropic/claude-haiku-5.5" and s.ocr_model == "google/gemini-4-hydrogen"
    assert s.openrouter_base_url == "https://openrouter.ai/api/v1"
    assert (s.sweep_secret, s.run_sweeper, s.sweep_interval_s) == ("", False, 300)
    assert (s.missed_alert_threshold, s.low_stock_days) == (2, 3)


def test_openrouter_key_turns_on_agent_and_ocr(monkeypatch):
    clean(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    s = load_settings()
    assert (s.router, s.ocr_provider) == ("llm", "openrouter")


def test_sarvam_key_turns_on_stt(monkeypatch):
    clean(monkeypatch)
    monkeypatch.setenv("SARVAM_API_KEY", "k")
    assert load_settings().stt_mode == "sarvam"


def test_ocr_provider_choices(monkeypatch):
    clean(monkeypatch)
    monkeypatch.setenv("OCR_PROVIDER", "openrouter")
    s = load_settings()
    assert s.ocr_provider == "fixture" and s.ocr_unavailable is True
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    s = load_settings()
    assert s.ocr_provider == "openrouter" and s.ocr_unavailable is False
    monkeypatch.setenv("OCR_PROVIDER", "fixture")
    assert load_settings().ocr_provider == "fixture"
    monkeypatch.setenv("OCR_PROVIDER", "gemini")
    assert load_settings().ocr_provider == "openrouter"


def test_models_and_numbers_from_env_with_bad_values_falling_back(monkeypatch):
    clean(monkeypatch)
    monkeypatch.setenv("AGENT_MODEL", "x/agent")
    monkeypatch.setenv("OCR_MODEL", "x/ocr")
    monkeypatch.setenv("LOW_STOCK_DAYS", "soon")
    monkeypatch.setenv("MISSED_ALERT_THRESHOLD", "0")
    monkeypatch.setenv("SWEEP_INTERVAL_S", "60")
    monkeypatch.setenv("RUN_SWEEPER", "1")
    s = load_settings()
    assert (s.agent_model, s.ocr_model) == ("x/agent", "x/ocr")
    assert (s.low_stock_days, s.missed_alert_threshold, s.sweep_interval_s) == (3, 2, 60)
    assert s.run_sweeper is True


def test_clock_returns_aware_utc_and_can_be_replaced():
    assert Clock().now().tzinfo == timezone.utc

    class Fixed(Clock):
        def now(self):
            return "fixed"

    assert Fixed().now() == "fixed"
