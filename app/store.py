"""Storage for cards and events.

SQLite (a file in DATA_DIR) by default. Postgres when DATABASE_URL is set, for hosts whose
filesystem does not last, such as free Render web services.
"""

import base64
import json
import secrets
import sqlite3
import threading
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
    id TEXT PRIMARY KEY,
    short_code TEXT UNIQUE,
    created_at TEXT NOT NULL,
    language TEXT NOT NULL,
    source TEXT NOT NULL,
    private INTEGER NOT NULL DEFAULT 0,
    handoff TEXT NOT NULL DEFAULT 'link',
    source_text TEXT NOT NULL,
    items_json TEXT NOT NULL,
    reader_mode TEXT NOT NULL,
    edits INTEGER NOT NULL DEFAULT 0,
    seconds_to_confirm INTEGER NOT NULL DEFAULT 0,
    clinic_label TEXT,
    repeat_of TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id {event_id},
    card_id TEXT NOT NULL REFERENCES cards(id),
    kind TEXT NOT NULL,
    item_n INTEGER,
    correct INTEGER,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tts_cache (
    key TEXT PRIMARY KEY,
    audio TEXT NOT NULL,
    chars INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    """Shared logic. Subclasses supply connections, placeholder style and schema details."""

    placeholder = "?"
    event_id = "INTEGER PRIMARY KEY AUTOINCREMENT"
    integrity_errors: tuple = (sqlite3.IntegrityError,)

    def _connect(self):
        raise NotImplementedError

    def _sql(self, sql: str) -> str:
        return sql.replace("?", self.placeholder)

    def _run(self, sql: str, params: tuple = (), fetch: str | None = None):
        with self._connect() as conn:
            cursor = conn.execute(self._sql(sql), params)
            if fetch == "one":
                row = cursor.fetchone()
                return dict(row) if row else None
            if fetch == "all":
                return [dict(r) for r in cursor.fetchall()]
            return None

    def _create_schema(self) -> None:
        with self._connect() as conn:
            for statement in _SCHEMA.format(event_id=self.event_id).split(";"):
                if statement.strip():
                    conn.execute(statement)
        # Databases created before these columns existed get them added.
        for column in ("clinic_label", "repeat_of"):
            self._add_column(column)

    def _add_column(self, column: str) -> None:
        try:
            self._run(f"ALTER TABLE cards ADD COLUMN {column} TEXT")
        except sqlite3.OperationalError as exc:
            if "duplicate column" not in str(exc):
                raise

    def _new_short_code(self) -> str:
        for _ in range(50):
            code = f"{secrets.randbelow(1_000_000):06d}"
            if not self._run("SELECT 1 AS hit FROM cards WHERE short_code = ?", (code,), "one"):
                return code
        raise RuntimeError("could not allocate a short code")

    def create_card(self, *, language: str, source: str, private: bool, handoff: str,
                    source_text: str, items: list, reader_mode: str,
                    edits: int, seconds_to_confirm: int,
                    clinic_label: str | None = None, repeat_of: str | None = None) -> dict:
        card_id = secrets.token_urlsafe(16)  # 22 characters
        for attempt in range(5):
            short_code = None if handoff == "play_only" else self._new_short_code()
            try:
                self._run(
                    "INSERT INTO cards (id, short_code, created_at, language, source, private, handoff,"
                    " source_text, items_json, reader_mode, edits, seconds_to_confirm,"
                    " clinic_label, repeat_of)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (card_id, short_code, _now(), language, source, int(private), handoff,
                     source_text, json.dumps(items, ensure_ascii=False), reader_mode,
                     edits, seconds_to_confirm, clinic_label, repeat_of))
                break
            except self.integrity_errors:   # a short code was taken between check and insert
                if attempt == 4:
                    raise
        return self.get_card(card_id)

    def get_card(self, card_id: str) -> dict | None:
        card = self._run("SELECT * FROM cards WHERE id = ?", (card_id,), "one")
        if card is None:
            return None
        card["items"] = json.loads(card.pop("items_json"))
        card["private"] = bool(card["private"])
        return card

    def find_by_short_code(self, short_code: str) -> str | None:
        row = self._run("SELECT id FROM cards WHERE short_code = ?", (short_code,), "one")
        return row["id"] if row else None

    def add_event(self, card_id: str, kind: str, item_n: int | None, correct: bool | None) -> None:
        self._run("INSERT INTO events (card_id, kind, item_n, correct, created_at) VALUES (?, ?, ?, ?, ?)",
                  (card_id, kind, item_n, None if correct is None else int(correct), _now()))

    def events(self, card_id: str) -> list[dict]:
        return self._run("SELECT * FROM events WHERE card_id = ? ORDER BY id", (card_id,), "all")

    # ---- hosted voice cache (audio kept as base64 text so both databases store it the same way)
    def tts_get(self, key: str) -> bytes | None:
        row = self._run("SELECT audio FROM tts_cache WHERE key = ?", (key,), "one")
        return base64.b64decode(row["audio"]) if row else None

    def tts_put(self, key: str, audio: bytes, chars: int) -> None:
        self._run("INSERT INTO tts_cache (key, audio, chars, created_at) VALUES (?, ?, ?, ?)"
                  " ON CONFLICT (key) DO NOTHING",
                  (key, base64.b64encode(audio).decode("ascii"), chars, _now()))

    def tts_chars_since(self, day: str) -> int:
        row = self._run("SELECT COALESCE(SUM(chars), 0) AS total FROM tts_cache WHERE created_at >= ?",
                        (day,), "one")
        return int(row["total"])

    def reset_for_tests(self) -> None:
        self._run("DELETE FROM tts_cache")
        self._run("DELETE FROM events")
        self._run("DELETE FROM cards")


class SqliteStore(Store):
    def __init__(self, data_dir: Path):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "bolparchi.db"
        self._create_schema()

    @contextmanager
    def _connect(self):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.row_factory = sqlite3.Row
            with conn:   # commit on success, roll back on error
                yield conn


class PostgresStore(Store):
    placeholder = "%s"
    event_id = "BIGSERIAL PRIMARY KEY"

    def _add_column(self, column: str) -> None:
        self._run(f"ALTER TABLE cards ADD COLUMN IF NOT EXISTS {column} TEXT")

    def __init__(self, database_url: str):
        import psycopg   # only needed when DATABASE_URL is set
        from psycopg.rows import dict_row

        self._psycopg, self._dict_row, self.url = psycopg, dict_row, database_url
        self.integrity_errors = (psycopg.errors.IntegrityError,)
        # One open connection per worker thread: opening an encrypted connection to a hosted
        # database costs several round trips, far more than the query itself.
        self._local = threading.local()
        self._create_schema()

    @contextmanager
    def _connect(self):
        conn = getattr(self._local, "conn", None)
        if conn is None or conn.closed:
            conn = self._psycopg.connect(self.url, row_factory=self._dict_row, autocommit=True)
            self._local.conn = conn
        try:
            yield conn
        except self._psycopg.OperationalError:
            # The server dropped the connection (for example after scaling to zero): start fresh next time.
            conn.close()
            self._local.conn = None
            raise

    def _run(self, sql: str, params: tuple = (), fetch: str | None = None):
        try:
            return super()._run(sql, params, fetch)
        except self._psycopg.OperationalError:
            return super()._run(sql, params, fetch)   # one retry on a fresh connection


def open_store(data_dir: Path, database_url: str = "") -> Store:
    if database_url:
        return PostgresStore(database_url)
    return SqliteStore(data_dir)
