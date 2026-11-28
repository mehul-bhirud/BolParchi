"""SQLite storage for cards and events. Standard library only."""

import json
import secrets
import sqlite3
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
    seconds_to_confirm INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id TEXT NOT NULL REFERENCES cards(id),
    kind TEXT NOT NULL,
    item_n INTEGER,
    correct INTEGER,
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, data_dir: Path):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "bolparchi.db"
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def _new_short_code(self, conn: sqlite3.Connection) -> str:
        for _ in range(50):
            code = f"{secrets.randbelow(1_000_000):06d}"
            if not conn.execute("SELECT 1 FROM cards WHERE short_code = ?", (code,)).fetchone():
                return code
        raise RuntimeError("could not allocate a short code")

    def create_card(self, *, language: str, source: str, private: bool, handoff: str,
                    source_text: str, items: list, reader_mode: str,
                    edits: int, seconds_to_confirm: int) -> dict:
        card_id = secrets.token_urlsafe(16)  # 22 characters
        for attempt in range(5):
            try:
                self._insert(card_id, language, source, private, handoff, source_text, items,
                             reader_mode, edits, seconds_to_confirm)
                break
            except sqlite3.IntegrityError:   # a short code was taken between check and insert
                if attempt == 4:
                    raise
        return self.get_card(card_id)

    def _insert(self, card_id, language, source, private, handoff, source_text, items,
                reader_mode, edits, seconds_to_confirm) -> None:
        with self._connect() as conn:
            short_code = None if handoff == "play_only" else self._new_short_code(conn)
            conn.execute(
                "INSERT INTO cards (id, short_code, created_at, language, source, private, handoff,"
                " source_text, items_json, reader_mode, edits, seconds_to_confirm)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (card_id, short_code, _now(), language, source, int(private), handoff,
                 source_text, json.dumps(items, ensure_ascii=False), reader_mode,
                 edits, seconds_to_confirm),
            )

    def get_card(self, card_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM cards WHERE id = ?", (card_id,)).fetchone()
        if row is None:
            return None
        card = dict(row)
        card["items"] = json.loads(card.pop("items_json"))
        card["private"] = bool(card["private"])
        return card

    def find_by_short_code(self, short_code: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM cards WHERE short_code = ?", (short_code,)).fetchone()
        return row["id"] if row else None

    def add_event(self, card_id: str, kind: str, item_n: int | None, correct: bool | None) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO events (card_id, kind, item_n, correct, created_at) VALUES (?, ?, ?, ?, ?)",
                (card_id, kind, item_n, None if correct is None else int(correct), _now()),
            )

    def events(self, card_id: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM events WHERE card_id = ? ORDER BY id", (card_id,)).fetchall()
        return [dict(r) for r in rows]
