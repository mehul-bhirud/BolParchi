"""Settings read from the environment (app/config.py)."""

from pathlib import Path

from app.config import load_settings

VARS = ("DATA_DIR", "PUBLIC_BASE_URL", "RENDER_EXTERNAL_URL", "VERCEL",
        "VERCEL_PROJECT_PRODUCTION_URL", "DATABASE_URL", "POSTGRES_URL", "TRUSTED_PROXY")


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
