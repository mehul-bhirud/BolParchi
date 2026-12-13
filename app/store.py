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
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from app.domain import schedule, stock as stock_rules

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
CREATE TABLE IF NOT EXISTS patients (
    id TEXT PRIMARY KEY,
    language TEXT NOT NULL,
    tz TEXT NOT NULL,
    slot_times TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL,
    patient_id TEXT REFERENCES patients(id),
    push_token TEXT,
    language TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pairing_codes (
    code TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(id),
    expires_at TEXT NOT NULL,
    used_at TEXT
);
CREATE TABLE IF NOT EXISTS medicines (
    id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(id),
    item TEXT NOT NULL,
    brand TEXT,
    generic TEXT,
    start_date TEXT NOT NULL,
    end_date TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    schedulable INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL,
    created_at TEXT NOT NULL,
    starts_at TEXT
);
CREATE TABLE IF NOT EXISTS dose_events (
    id {event_id},
    patient_id TEXT NOT NULL REFERENCES patients(id),
    medicine_id TEXT NOT NULL REFERENCES medicines(id),
    dose_date TEXT NOT NULL,
    slot TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    answered_at TEXT,
    source TEXT,
    CONSTRAINT uq_dose_slot UNIQUE (medicine_id, dose_date, slot)
);
CREATE TABLE IF NOT EXISTS stock (
    medicine_id TEXT PRIMARY KEY REFERENCES medicines(id),
    units DOUBLE PRECISION NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stock_events (
    id {event_id},
    medicine_id TEXT NOT NULL REFERENCES medicines(id),
    delta DOUBLE PRECISION NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pending_actions (
    patient_id TEXT PRIMARY KEY REFERENCES patients(id),
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    id {event_id},
    patient_id TEXT NOT NULL REFERENCES patients(id),
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL,
    delivered_at TEXT,
    dedupe_key TEXT
);
CREATE TABLE IF NOT EXISTS recordings (
    id {event_id},
    patient_id TEXT NOT NULL REFERENCES patients(id),
    path TEXT NOT NULL,
    transcript TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversation_turns (
    id {event_id},
    patient_id TEXT NOT NULL REFERENCES patients(id),
    device_id TEXT NOT NULL,
    role TEXT NOT NULL,
    transcript TEXT NOT NULL,
    reply TEXT NOT NULL,
    intent TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_conversation_device ON conversation_turns (device_id, patient_id, created_at);
CREATE TABLE IF NOT EXISTS spoken_lines (
    key TEXT PRIMARY KEY,
    language TEXT NOT NULL,
    text TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _iso(moment: datetime) -> str:
    """UTC text in one fixed shape, so stored times compare correctly as strings."""
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _alert_stamp(moment: datetime) -> str:
    """Like `_iso` but with microseconds, so alerts made in one second still order against a cursor."""
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


PAIRING_SECONDS = 600
DOSE_STATUSES = ("pending", "taken", "missed", "skipped")
_DEVICE_FIELDS = ("language", "push_token", "patient_id")
_PATIENT_FIELDS = ("language", "tz", "slot_times")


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
            if fetch == "count":
                return cursor.rowcount
            return None

    def _create_schema(self) -> None:
        with self._connect() as conn:
            for statement in _SCHEMA.format(event_id=self.event_id).split(";"):
                if statement.strip():
                    conn.execute(statement)
        # Databases created before these columns existed get them added.
        for table, column in (("cards", "clinic_label"), ("cards", "repeat_of"), ("alerts", "dedupe_key")):
            self._add_column(table, column)
        self._run("CREATE UNIQUE INDEX IF NOT EXISTS uq_alert_dedupe ON alerts (patient_id, dedupe_key)")

    def _add_column(self, table: str, column: str) -> None:
        try:
            self._run(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")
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
        for table in ("conversation_turns", "tts_cache", "events", "cards", "spoken_lines", "recordings", "alerts",
                      "pending_actions", "stock_events", "stock", "dose_events", "medicines",
                      "pairing_codes", "devices", "patients"):
            self._run(f"DELETE FROM {table}")

    # ---- identity: patients, devices, pairing codes
    def create_patient(self, language: str, tz: str = schedule.DEFAULT_TZ,
                       slot_times: dict | None = None) -> dict:
        patient_id = secrets.token_urlsafe(12)
        times = dict(slot_times or schedule.DEFAULT_SLOT_TIMES)
        self._run("INSERT INTO patients (id, language, tz, slot_times, created_at) VALUES (?, ?, ?, ?, ?)",
                  (patient_id, language, tz, json.dumps(times), _now()))
        return self.get_patient(patient_id)

    def get_patient(self, patient_id: str) -> dict | None:
        row = self._run("SELECT * FROM patients WHERE id = ?", (patient_id,), "one")
        if row is not None:
            row["slot_times"] = json.loads(row["slot_times"])
        return row

    def list_patients(self) -> list[dict]:
        rows = self._run("SELECT id FROM patients ORDER BY created_at, id", (), "all")
        return [self.get_patient(r["id"]) for r in rows]

    def update_patient(self, patient_id: str, **fields) -> None:
        self._update("patients", patient_id, fields, _PATIENT_FIELDS)
        if "slot_times" in fields:
            self._bump(patient_id)

    def create_device(self, role: str, language: str, patient_id: str | None,
                      token_hash: str) -> dict:
        device_id = secrets.token_urlsafe(12)
        self._run("INSERT INTO devices (id, token_hash, role, patient_id, language, created_at)"
                  " VALUES (?, ?, ?, ?, ?, ?)",
                  (device_id, token_hash, role, patient_id, language, _now()))
        return self._run("SELECT * FROM devices WHERE id = ?", (device_id,), "one")

    def device_by_token_hash(self, token_hash: str) -> dict | None:
        return self._run("SELECT * FROM devices WHERE token_hash = ?", (token_hash,), "one")

    def list_devices(self, patient_id: str, role: str | None = None) -> list[dict]:
        sql, params = "SELECT * FROM devices WHERE patient_id = ?", (patient_id,)
        if role:
            sql, params = sql + " AND role = ?", params + (role,)
        return self._run(sql + " ORDER BY created_at, id", params, "all")

    def update_device(self, device_id: str, **fields) -> None:
        self._update("devices", device_id, fields, _DEVICE_FIELDS)

    def _update(self, table: str, row_id: str, fields: dict, allowed: tuple) -> None:
        unknown = set(fields) - set(allowed)
        if unknown:
            raise ValueError(f"cannot update {sorted(unknown)} on {table}")
        if not fields:
            return
        values = [json.dumps(v) if k == "slot_times" else v for k, v in fields.items()]
        assignments = ", ".join(f"{k} = ?" for k in fields)
        self._run(f"UPDATE {table} SET {assignments} WHERE id = ?", (*values, row_id))

    def new_pairing_code(self, patient_id: str, now: datetime) -> dict:
        self._run("DELETE FROM pairing_codes WHERE patient_id = ? AND used_at IS NULL", (patient_id,))
        expires_at = _iso(now + timedelta(seconds=PAIRING_SECONDS))
        for _ in range(50):
            code = f"{secrets.randbelow(1_000_000):06d}"
            try:
                self._run("INSERT INTO pairing_codes (code, patient_id, expires_at) VALUES (?, ?, ?)",
                          (code, patient_id, expires_at))
                return {"code": code, "expires_at": expires_at}
            except self.integrity_errors:   # code already in the table, used or not
                continue
        raise RuntimeError("could not allocate a pairing code")

    def use_pairing_code(self, code: str, now: datetime) -> str | None:
        """Single use: the first caller gets the patient id, later callers get None."""
        stamp = _iso(now)
        claimed = self._run("UPDATE pairing_codes SET used_at = ? WHERE code = ? AND used_at IS NULL"
                            " AND expires_at >= ?", (stamp, code, stamp), "count")
        if claimed != 1:
            return None
        row = self._run("SELECT patient_id FROM pairing_codes WHERE code = ?", (code,), "one")
        return row["patient_id"]

    # ---- regimen: medicines and doses
    def _bump(self, patient_id: str) -> None:
        self._run("UPDATE patients SET version = version + 1 WHERE id = ?", (patient_id,))

    def state_version(self, patient_id: str) -> int:
        row = self._run("SELECT version FROM patients WHERE id = ?", (patient_id,), "one")
        return int(row["version"]) if row else 0

    @staticmethod
    def _medicine(row: dict | None) -> dict | None:
        if row is not None:
            row["item"] = json.loads(row["item"])
            row["active"] = bool(row["active"])
            row["schedulable"] = bool(row["schedulable"])
        return row

    def get_medicine(self, medicine_id: str) -> dict | None:
        return self._medicine(self._run("SELECT * FROM medicines WHERE id = ?", (medicine_id,), "one"))

    def save_medicines(self, patient_id: str, entries: list[dict], start_date: date,
                       *, now: datetime | None = None) -> list[dict]:
        """Each entry is {"item", "schedulable", "source"}. Countable medicines start at zero stock.

        With `now`, doses on the start date whose slot already passed are never created.
        """
        starts_at = _iso(now) if now else None
        saved = []
        for entry in entries:
            item = entry["item"]
            medicine_id = secrets.token_urlsafe(10)
            end = schedule.end_date(start_date, item)
            self._run(
                "INSERT INTO medicines (id, patient_id, item, brand, generic, start_date, end_date,"
                " active, schedulable, source, created_at, starts_at) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)",
                (medicine_id, patient_id, json.dumps(item, ensure_ascii=False),
                 item.get("name_matched") or item.get("name_heard") or None, item.get("generic"),
                 start_date.isoformat(), end.isoformat() if end else None,
                 int(bool(entry.get("schedulable"))), entry.get("source", "voice"), _now(), starts_at))
            if stock_rules.is_countable(item):
                self._run("INSERT INTO stock (medicine_id, units, updated_at) VALUES (?, 0, ?)",
                          (medicine_id, _now()))
            saved.append(self.get_medicine(medicine_id))
        if saved:
            self._bump(patient_id)
        return saved

    def list_medicines(self, patient_id: str, active_only: bool = True) -> list[dict]:
        sql = "SELECT * FROM medicines WHERE patient_id = ?"
        if active_only:
            sql += " AND active = 1"
        rows = self._run(sql + " ORDER BY created_at, id", (patient_id,), "all")
        return [self._medicine(r) for r in rows]

    def set_medicine_times(self, medicine_id: str, changes: dict) -> dict:
        """Set or clear (None) a medicine's own HH:MM per slot; other slots stay as they are."""
        med = self.get_medicine(medicine_id)
        times = {**(med["item"].get("times") or {}), **changes}
        times = {slot: at for slot, at in times.items() if at}
        item = {**med["item"], "times": times}
        self._run("UPDATE medicines SET item = ? WHERE id = ?", (json.dumps(item, ensure_ascii=False), medicine_id))
        self._bump(med["patient_id"])
        return self.get_medicine(medicine_id)

    def deactivate_medicine(self, medicine_id: str, now: datetime) -> None:
        """Stop a medicine: end it today and skip its doses that have not yet come due."""
        med = self.get_medicine(medicine_id)
        patient = self.get_patient(med["patient_id"])
        today = now.astimezone(schedule.zone(patient["tz"])).date()
        self._run("UPDATE medicines SET active = 0, end_date = ? WHERE id = ?",
                  (today.isoformat(), medicine_id))
        for dose in self._run("SELECT * FROM dose_events WHERE medicine_id = ? AND status = 'pending'",
                              (medicine_id,), "all"):
            dose["times"] = med["item"].get("times")
            if schedule.dose_datetime(dose, patient["slot_times"], patient["tz"]) > now:
                self._run("UPDATE dose_events SET status = 'skipped', answered_at = ?, source = 'system'"
                          " WHERE id = ?", (_iso(now), dose["id"]))
        self._bump(med["patient_id"])

    def ensure_doses(self, patient_id: str, day: date) -> list[dict]:
        """Create the day's pending doses once, then return every dose row for that day."""
        meds = [m for m in self.list_medicines(patient_id) if m["schedulable"]]
        patient = self.get_patient(patient_id)
        starts = {m["id"]: datetime.fromisoformat(m["starts_at"]) for m in meds
                  if m["starts_at"] and schedule.as_date(m["start_date"]) == day}
        for medicine_id, slot in schedule.doses_for_day(meds, day):
            begin = starts.get(medicine_id)
            own = next(m["item"].get("times") for m in meds if m["id"] == medicine_id)
            if begin and schedule.slot_datetime(day, slot, patient["slot_times"], patient["tz"], own) < begin:
                continue
            self._run("INSERT INTO dose_events (patient_id, medicine_id, dose_date, slot, status)"
                      " VALUES (?, ?, ?, ?, 'pending') ON CONFLICT (medicine_id, dose_date, slot) DO NOTHING",
                      (patient_id, medicine_id, day.isoformat(), slot))
        return self.list_doses(patient_id, day, day)

    def list_doses(self, patient_id: str, start: date, end: date) -> list[dict]:
        rows = self._run("SELECT * FROM dose_events WHERE patient_id = ? AND dose_date >= ?"
                         " AND dose_date <= ? ORDER BY dose_date, id",
                         (patient_id, start.isoformat(), end.isoformat()), "all")
        own = {r["id"]: json.loads(r["item"]).get("times") for r in self._run(
            "SELECT id, item FROM medicines WHERE patient_id = ?", (patient_id,), "all")}
        for row in rows:
            row["times"] = own.get(row["medicine_id"])
        order = {slot: n for n, slot in enumerate(schedule.SLOTS)}
        return sorted(rows, key=lambda r: (r["dose_date"], order[r["slot"]], r["id"]))

    def set_dose_status(self, dose_id: int, status: str, now: datetime, source: str) -> None:
        if status not in DOSE_STATUSES:
            raise ValueError(f"unknown dose status {status!r}")
        dose = self._run("SELECT patient_id FROM dose_events WHERE id = ?", (dose_id,), "one")
        self._run("UPDATE dose_events SET status = ?, answered_at = ?, source = ? WHERE id = ?",
                  (status, _iso(now), source, dose_id))
        self._bump(dose["patient_id"])

    # ---- stock
    def stock_get(self, medicine_id: str) -> float | None:
        row = self._run("SELECT units FROM stock WHERE medicine_id = ?", (medicine_id,), "one")
        return float(row["units"]) if row else None

    def stock_change(self, medicine_id: str, delta: float, reason: str, now: datetime) -> float:
        """Apply a change, never going below zero. The recorded event holds the real change."""
        stamp = _iso(now)
        before = self.stock_get(medicine_id)
        if before is None:
            self._run("INSERT INTO stock (medicine_id, units, updated_at) VALUES (?, 0, ?)"
                      " ON CONFLICT (medicine_id) DO NOTHING", (medicine_id, stamp))
            before = 0.0
        after = max(0.0, before + delta)
        self._run("UPDATE stock SET units = ?, updated_at = ? WHERE medicine_id = ?",
                  (after, stamp, medicine_id))
        self._run("INSERT INTO stock_events (medicine_id, delta, reason, created_at) VALUES (?, ?, ?, ?)",
                  (medicine_id, after - before, reason, stamp))
        self._bump(self.get_medicine(medicine_id)["patient_id"])
        return after

    def stock_added(self, medicine_id: str) -> bool:
        """True once any pack or top-up has put units in; a saved medicine alone does not."""
        return self._run("SELECT 1 FROM stock_events WHERE medicine_id = ? AND delta > 0 LIMIT 1",
                         (medicine_id,), "one") is not None

    def stock_events(self, medicine_id: str) -> list[dict]:
        return self._run("SELECT * FROM stock_events WHERE medicine_id = ? ORDER BY id",
                         (medicine_id,), "all")

    # ---- the one open question per patient
    def pending_get(self, patient_id: str, now: datetime) -> dict | None:
        row = self._run("SELECT * FROM pending_actions WHERE patient_id = ?", (patient_id,), "one")
        if row is None:
            return None
        if row["expires_at"] <= _iso(now):
            self.pending_clear(patient_id, row["kind"], row["expires_at"])
            return None
        row["payload"] = json.loads(row["payload"])
        return row

    # ---- short conversation memory: one row per exchange
    def _memory_expire(self, patient_id: str, now: datetime, max_age_minutes: int) -> None:
        """Delete this patient's exchanges older than the age limit."""
        cutoff = _alert_stamp(now - timedelta(minutes=max_age_minutes))
        self._run("DELETE FROM conversation_turns WHERE patient_id = ? AND created_at < ?",
                  (patient_id, cutoff))

    def memory_add(self, patient_id: str, device_id: str, role: str, transcript: str,
                   reply: str, intent: str | None, now: datetime, max_age_minutes: int = 30) -> None:
        self._memory_expire(patient_id, now, max_age_minutes)
        self._run("INSERT INTO conversation_turns (patient_id, device_id, role, transcript, reply,"
                  " intent, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                  (patient_id, device_id, role, transcript, reply, intent, _alert_stamp(now)))

    def memory_recent(self, patient_id: str, device_id: str, now: datetime,
                      limit: int = 6, max_age_minutes: int = 30) -> list[dict]:
        """Drop this patient's exchanges past the age limit, then return the latest ones, oldest first."""
        self._memory_expire(patient_id, now, max_age_minutes)
        rows = self._run("SELECT role, transcript, reply, intent, created_at FROM conversation_turns"
                         " WHERE patient_id = ? AND device_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                         (patient_id, device_id, limit), "all")
        return rows[::-1]

    def pending_put(self, patient_id: str, kind: str, payload: dict, expires_at: datetime) -> None:
        self._run("INSERT INTO pending_actions (patient_id, kind, payload, expires_at) VALUES (?, ?, ?, ?)"
                  " ON CONFLICT (patient_id) DO UPDATE SET kind = excluded.kind,"
                  " payload = excluded.payload, expires_at = excluded.expires_at",
                  (patient_id, kind, json.dumps(payload, ensure_ascii=False), _iso(expires_at)))

    def pending_clear(self, patient_id: str, kind: str | None = None, expires_at: str | None = None) -> bool:
        """Delete the row (only if it still has this kind and expiry, when given); True when removed."""
        sql, args = "DELETE FROM pending_actions WHERE patient_id = ?", [patient_id]
        if kind is not None:
            sql += " AND kind = ? AND expires_at = ?"
            args += [kind, expires_at]
        return self._run(sql, tuple(args), "count") > 0

    # ---- guardian alerts, recordings and spoken lines
    @staticmethod
    def _alert(row: dict) -> dict:
        row["payload"] = json.loads(row["payload"])
        return row

    def add_alert(self, patient_id: str, kind: str, payload: dict, now: datetime,
                  dedupe_key: str | None = None) -> dict | None:
        """Store an alert; with a `dedupe_key` already used for this patient nothing is stored and None returns."""
        stamp = _alert_stamp(now)
        made = self._run("INSERT INTO alerts (patient_id, kind, payload, created_at, dedupe_key)"
                         " VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                         (patient_id, kind, json.dumps(payload), stamp, dedupe_key), "count")
        if not made:
            return None
        self._bump(patient_id)
        row = self._run("SELECT * FROM alerts WHERE patient_id = ? AND kind = ? AND created_at = ?"
                        " ORDER BY id DESC", (patient_id, kind, stamp), "one")
        return self._alert(row)

    def list_alerts(self, patient_id: str, since: datetime | None = None) -> list[dict]:
        """Alerts created strictly after `since`, oldest first. With no `since`, the latest 50."""
        if since is not None:
            rows = self._run("SELECT * FROM alerts WHERE patient_id = ? AND created_at > ? ORDER BY id",
                             (patient_id, _alert_stamp(since)), "all")
        else:
            rows = self._run("SELECT * FROM alerts WHERE patient_id = ? ORDER BY id DESC LIMIT 50",
                             (patient_id,), "all")[::-1]
        return [self._alert(r) for r in rows]

    def mark_alert_delivered(self, alert_id: int, now: datetime) -> None:
        self._run("UPDATE alerts SET delivered_at = ? WHERE id = ?", (_iso(now), alert_id))

    def add_recording(self, patient_id: str, path: str, transcript: str | None, now: datetime) -> None:
        self._run("INSERT INTO recordings (patient_id, path, transcript, created_at) VALUES (?, ?, ?, ?)",
                  (patient_id, path, transcript, _iso(now)))

    def spoken_put(self, key: str, language: str, text: str) -> None:
        self._run("INSERT INTO spoken_lines (key, language, text) VALUES (?, ?, ?)"
                  " ON CONFLICT (key) DO NOTHING", (key, language, text))

    def spoken_get(self, key: str) -> dict | None:
        return self._run("SELECT * FROM spoken_lines WHERE key = ?", (key,), "one")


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

    def _add_column(self, table: str, column: str) -> None:
        self._run(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} TEXT")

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
