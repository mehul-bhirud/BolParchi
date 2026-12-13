"""BolParchi web app: speaker app, patient pages and JSON API (docs/architecture/technical-design.md)."""

import asyncio
import copy
import logging
import mimetypes
import os
import time
import unicodedata
from contextlib import asynccontextmanager
from pathlib import Path

import anyio.to_thread
import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool

from app import api_v2, sentences, sweeper
from app.agent.turn import TurnContext
from app.config import Clock, Settings, load_settings
from app.matching import load_drugs
from app.pipeline import read_text
from app.printview import render_print
from app.qr import qr_svg
from app.reader import SLOT_KEYS, new_item
from app.store import open_store
from app.tts import Voice, VoiceUnavailable

# Some systems (Windows) do not know .woff2; the self-hosted heading font needs the right type.
mimetypes.add_type("font/woff2", ".woff2")

APP_DIR = Path(__file__).parent
STATIC_DIR = APP_DIR / "static"

MAX_BODY_BYTES = 64 * 1024
MAX_ITEMS = 12
MAX_TEXT = 2000

SOURCES = ("clinician", "family_confirmed", "family_unconfirmed")
HANDOFFS = ("link", "play_only")
EVENT_KINDS = ("play_all", "play_item", "check")
LANGUAGE_INFO = [
    {"code": "hi", "name_native": "हिन्दी", "reviewed": True},
    {"code": "mr", "name_native": "मराठी", "reviewed": True},
    {"code": "en", "name_native": "English", "reviewed": True},
    {"code": "bn", "name_native": "বাংলা", "reviewed": False},
]

FORMS = ("tablet", "capsule", "syrup", "drops", "ointment", "inhaler", "injection", "other")
UNITS = ("tablet", "capsule", "ml", "spoon", "drops", "puff", "application")
FOODS = ("empty_stomach", "before", "after", "with")
REASONS = ("fever", "pain", "acidity", "cough", "vomiting")
NOT_SAID_FIELDS = ("amount", "unit", "slots", "food", "duration_days")
SECURITY_HEADERS = {
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
        "frame-ancestors 'none'"
    ),
}


# ---------------------------------------------------------------- request models

class ParseRequest(BaseModel):
    text: str = Field(max_length=MAX_TEXT)


class PreviewRequest(BaseModel):
    items: list[dict] = Field(max_length=MAX_ITEMS)
    language: str
    source: str
    private: bool = False


class CardRequest(BaseModel):
    source_text: str = Field(default="", max_length=MAX_TEXT)
    items: list[dict] = Field(min_length=1, max_length=MAX_ITEMS)
    language: str
    source: str | None = None
    private: bool = False
    handoff: str = "link"
    confirmed: StrictBool = False
    edits: int = Field(default=0, ge=0, le=10_000)
    seconds_to_confirm: int = Field(default=0, ge=0, le=86_400)
    clinic_label: str | None = Field(default=None, max_length=60)
    repeat_of: str | None = Field(default=None, max_length=64)


class EventRequest(BaseModel):
    kind: str
    item_n: int | None = Field(default=None, ge=1, le=MAX_ITEMS)
    correct: bool | None = None


# ---------------------------------------------------------------- helpers

def _fail(status: int, code: str, message: str):
    raise HTTPException(status_code=status, detail={"code": code, "message": message})


def _choice(value, allowed, field):
    if value is None or value in allowed:
        return value
    _fail(422, "invalid_item", f"{field} has an unknown value")


def _number(value, field, lo, hi, integer=False):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
        _fail(422, "invalid_item", f"{field} is out of range")
    return int(value) if integer else float(value)


_NAME_EXTRA = set(" -.+/%()'")


def _name(value, field):
    """A medicine name: letters (any script), digits and a few joiners; at most 6 words."""
    text = _text(value, field, 60) or ""
    ok = all(c.isalnum() or c in _NAME_EXTRA or unicodedata.category(c).startswith("M")
             for c in text)
    if not ok or len(text.split()) > 6:
        _fail(422, "invalid_item", f"{field} is not a medicine name")
    return text


_LABEL_EXTRA = set(" -.,&'()/")


def clinic_label(value) -> str | None:
    """A clinic or doctor name typed once on the speaker's device. Display only, never spoken."""
    text = (_text(value, "clinic_label", 60) or "").strip()
    if not text:
        return None
    ok = all(c.isalnum() or c in _LABEL_EXTRA or unicodedata.category(c).startswith("M") for c in text)
    if not ok or len(text.split()) > 8:
        _fail(422, "invalid_request", "clinic name has characters that are not allowed")
    return text


def _text(value, field, limit=120):
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > limit:
        _fail(422, "invalid_item", f"{field} is not valid text")
    return value


def clean_item(raw: dict, n: int, drugs: list) -> dict:
    """Rebuild an item from client data, keeping only known fields with valid values.

    The brand and generic name are re-derived from the drug list, never taken from the client."""
    item = new_item(n, _text(raw.get("source_text"), "source_text", MAX_TEXT) or "")
    item["name_heard"] = _name(raw.get("name_heard"), "name_heard")
    item["name_core"] = _name(raw.get("name_core"), "name_core")
    status = _choice(raw.get("match_status"), ("matched", "ambiguous", "unmatched"), "match_status")
    brand = _text(raw.get("name_matched"), "name_matched")
    drug = next((d for d in drugs if d["brand"] == brand), None)
    if status == "ambiguous":
        item["match_status"] = "ambiguous"
    elif drug is not None:
        item.update(name_matched=drug["brand"], generic=drug["generic"], match_status="matched")
    else:
        item["match_status"] = "unmatched"
    item["strength"] = _name(raw.get("strength"), "strength") or None
    item["form"] = _choice(raw.get("form"), FORMS, "form")
    item["amount"] = _number(raw.get("amount"), "amount", 0.25, 100)
    item["unit"] = _choice(raw.get("unit"), UNITS, "unit")
    item["unit_source"] = _choice(raw.get("unit_source"), ("said", "list", "speaker"), "unit_source")
    slots = raw.get("slots") or {}
    if not isinstance(slots, dict):
        _fail(422, "invalid_item", "slots is not valid")
    item["slots"] = {k: bool(slots.get(k)) for k in SLOT_KEYS}
    item["bedtime"] = bool(raw.get("bedtime")) and item["slots"]["night"]
    item["food"] = _choice(raw.get("food"), FOODS, "food")
    item["duration_days"] = _number(raw.get("duration_days"), "duration_days", 1, 365, integer=True)
    item["continue"] = bool(raw.get("continue"))
    item["as_needed"] = bool(raw.get("as_needed"))
    item["as_needed_reason"] = _choice(raw.get("as_needed_reason"), REASONS, "as_needed_reason")
    if item["as_needed"]:
        item["max_per_day"] = _number(raw.get("max_per_day"), "max_per_day", 1, 12, integer=True)
    item["special"] = bool(raw.get("special"))
    not_said = raw.get("not_said") or []
    if not isinstance(not_said, list):
        _fail(422, "invalid_item", "not_said is not valid")
    # "Not said" only stands while the field is still empty.
    filled = {"amount": item["amount"] is not None, "unit": item["unit"] is not None,
              "slots": any(item["slots"].values()), "food": item["food"] is not None,
              "duration_days": item["duration_days"] is not None}
    item["not_said"] = [f for f in NOT_SAID_FIELDS if f in not_said and not filled[f]]
    return item


def blocking_problems(item: dict) -> list:
    """Server-side Confirm gate. Client flags are ignored; everything is recomputed."""
    problems = []
    if item["match_status"] == "ambiguous":
        problems.append("name_ambiguous")
    if item["special"]:
        return problems
    said = lambda field: field not in item["not_said"]  # noqa: E731
    if item["amount"] is None and said("amount"):
        problems.append("amount_missing")
    if item["amount"] is not None and item["unit"] is None and said("unit"):
        problems.append("unit_missing")
    if not any(item["slots"].values()) and not item["as_needed"] and said("slots"):
        problems.append("timing_missing")
    if (item["duration_days"] is None and not item["continue"] and not item["as_needed"]
            and said("duration_days")):
        problems.append("duration_missing")
    return problems


def make_private(item: dict) -> dict:
    """Discard every name-bearing field (docs/architecture/technical-design.md section 4.5)."""
    item = copy.deepcopy(item)
    item.update(name_heard="", name_core="", name_matched=None, generic=None,
                match_options=[], strength=None, source_text="")
    return item


def check_questions(items: list, language: str) -> list:
    return [
        {"n": it["n"], "question": sentences.check_question(it["n"], language),
         "answer_slots": [k for k in SLOT_KEYS if it["slots"][k]]}
        for it in items
        if not it["as_needed"] and not it["special"] and any(it["slots"].values())
    ]


class _RateLimiter:
    """Small in-memory limiter: `limit` requests per `window` seconds per client address."""

    def __init__(self, limit: int, window: float):
        self.limit, self.window, self.hits = limit, window, {}

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        recent = [t for t in self.hits.get(key, []) if now - t < self.window]
        if len(recent) >= self.limit:
            self.hits[key] = recent
            return False
        recent.append(now)
        self.hits[key] = recent
        if len(self.hits) > 10_000:
            self.hits.clear()
        return True


# ---------------------------------------------------------------- application

def spoken_lines(card: dict) -> list:
    """Every line a patient can hear for this card, in a fixed order, without repeats.

    The audio route serves these by index, so text never comes from the client."""
    lang = card["language"]
    lines = [sentences.opening_line(lang, card["source"])]
    for item in card["items"]:
        lines += sentences.medicine_lines(item, lang)
    lines.append(sentences.closing_line(lang))
    lines += [q["question"] for q in check_questions(card["items"], lang)]
    lines += [sentences.ui_text(key, lang) for key in ("right", "wrong")]
    return list(dict.fromkeys(lines))


def create_app(settings: Settings | None = None, tts_client=None, *, clock=None, stt_client=None,
               push_client=None, llm_client=None, ocr_reader=None) -> FastAPI:
    """Build the app. The keyword arguments replace network clients and the clock in tests."""
    settings = settings or load_settings()
    if os.environ.get("VERCEL") and not settings.database_url:
        logging.getLogger("bolparchi").warning(
            "Running on Vercel without DATABASE_URL: cards live in /tmp and disappear. Add Neon Postgres.")
    # One keep-alive pool per app, shared by every outbound call (safe across threads).
    shared_http = httpx.Client(limits=httpx.Limits(
        max_connections=20, max_keepalive_connections=10, keepalive_expiry=60))

    @asynccontextmanager
    async def lifespan(_app):
        task = asyncio.create_task(sweeper.sweep_loop(_app.state.ctx)) if settings.run_sweeper else None
        yield
        if task:
            task.cancel()
        if _app.state.voice is not None:
            _app.state.voice.close()
        shared_http.close()

    app = FastAPI(title="BolParchi", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.settings = settings
    app.state.store = open_store(settings.data_dir, settings.database_url)
    app.state.drugs = load_drugs(APP_DIR / "data" / "drugs.csv")
    app.state.voice = Voice(settings, app.state.store, tts_client, http=shared_http) if settings.hosted_tts else None
    app.state.ctx = TurnContext(
        store=app.state.store, settings=settings, clock=clock or Clock(), drugs=app.state.drugs,
        voice=app.state.voice, reader=ocr_reader, llm_client=llm_client or shared_http,
        stt_client=stt_client or shared_http, push_client=push_client or shared_http,
        ocr_client=shared_http)
    parse_limit = _RateLimiter(60, 60)
    write_limit = _RateLimiter(120, 60)
    code_limit = _RateLimiter(20, 60)
    audio_limit = _RateLimiter(300, 60)
    repeat_limit = _RateLimiter(10, 60)

    def client_key(request: Request) -> str:
        if settings.trusted_proxy:
            # Set by the platform, not the visitor: Vercel's own header, else the last hop the proxy added.
            for header in ("x-vercel-forwarded-for", "x-real-ip"):
                value = request.headers.get(header, "").split(",")[0].strip()
                if value:
                    return value
            hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
            if hops:
                return hops[-1]
        return request.client.host if request.client else "unknown"

    def base_url(request: Request) -> str:
        return settings.public_base_url or str(request.base_url).rstrip("/")

    def clinic_of(card: dict) -> str | None:
        """Label shown on cards entered in doctor mode: the device's own label, else the server's."""
        if card["source"] != "clinician":
            return None
        return card.get("clinic_label") or settings.clinic_name or None

    def get_card_or_404(card_id: str) -> dict:
        card = app.state.store.get_card(card_id) if len(card_id) <= 64 else None
        if card is None:
            _fail(404, "not_found", "card not found")
        return card

    @app.middleware("http")
    async def guard(request: Request, call_next):
        is_turn = request.url.path == "/api/v2/turn"
        length = request.headers.get("content-length")
        limit = api_v2.MAX_TURN_BODY_BYTES if is_turn else MAX_BODY_BYTES
        too_large = JSONResponse({"error": {"code": "too_large", "message": "request too large"}},
                                 status_code=413)
        if is_turn:
            # Look the device up off the event loop once; the route's auth reuses it.
            request.state.device = await anyio.to_thread.run_sync(
                api_v2.device_for, app.state.store, request.headers.get("authorization"))
        if is_turn and request.state.device is None:
            return JSONResponse({"error": {"code": "unauthorized", "message": "missing or unknown device token"}},
                                status_code=401)
        if length and length.isdigit() and int(length) > limit:
            return too_large
        response = await call_next(request)
        if is_turn and response.status_code == 413 and response.media_type != "application/json":
            return too_large
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if request.url.path.startswith(("/c/", "/api/cards/", "/k/")):
            response.headers["X-Robots-Tag"] = "noindex"
            response.headers["Cache-Control"] = "no-store"
        elif request.url.path.startswith("/static/") or request.url.path == "/":
            # Revalidate (ETag) on every load so a new deploy is never mixed with old CSS or JS.
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error",
                                                                  "message": str(exc.detail)}
        return JSONResponse({"error": detail}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError):
        return JSONResponse({"error": {"code": "invalid_request", "message": "request is not valid"}},
                            status_code=422)

    # ---------------- pages

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/")
    def speaker_app():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/c/{card_id}")
    def patient_page(card_id: str):
        if app.state.store.get_card(card_id) is None:
            return FileResponse(STATIC_DIR / "notfound.html", status_code=404)
        return FileResponse(STATIC_DIR / "card.html")

    @app.get("/c/{card_id}/print")
    def print_page(card_id: str, request: Request):
        card = app.state.store.get_card(card_id) if len(card_id) <= 64 else None
        if card is None:
            return FileResponse(STATIC_DIR / "notfound.html", status_code=404)
        url = f"{base_url(request)}/c/{card['id']}"
        qr = qr_svg(url) if card["handoff"] == "link" else None
        html = render_print(card, qr, url if qr else None, clinic_of(card) or "")
        return Response(html, media_type="text/html; charset=utf-8")

    @app.get("/k/{short_code}")
    def open_by_code(short_code: str, request: Request):
        if not code_limit.allow(client_key(request)):
            _fail(429, "rate_limited", "too many attempts, wait a minute")
        card_id = app.state.store.find_by_short_code(short_code) if short_code.isdigit() else None
        if card_id is None:
            return FileResponse(STATIC_DIR / "notfound.html", status_code=404)
        return RedirectResponse(f"/c/{card_id}", status_code=303)

    # ---------------- API

    @app.get("/api/config")
    def config():
        return {"reader_model": settings.reader_model, "hosted_tts": settings.hosted_tts,
                "languages": LANGUAGE_INFO}

    @app.post("/api/parse")
    def parse(body: ParseRequest, request: Request):
        if not parse_limit.allow(client_key(request)):
            _fail(429, "rate_limited", "too many requests, wait a minute")
        result = read_text(body.text, app.state.drugs)
        return {"items": result["items"], "unused": result["unused"], "reader_mode": "rules"}

    @app.get("/api/repeat")
    def repeat(ref: str, request: Request):
        """Medicines of an earlier card, to start a new card from (same medicines again)."""
        if not repeat_limit.allow(client_key(request)):
            _fail(429, "rate_limited", "too many attempts, wait a minute")
        ref = ref.strip().rstrip("/")
        if ref.isdigit():
            card_id = app.state.store.find_by_short_code(ref)
        else:
            card_id = ref.rsplit("/c/", 1)[-1].split("/")[0] if "/c/" in ref else ref
        card = app.state.store.get_card(card_id) if card_id and len(card_id) <= 64 else None
        if card is None:
            _fail(404, "not_found", "no card with that code or link")
        if card["private"]:
            _fail(409, "private_card", "a private card keeps no medicine names, so it cannot be copied")
        return {"source_card": card["id"], "created_at": card["created_at"],
                "language": card["language"], "items": card["items"]}

    @app.get("/api/drugs")
    def drugs(q: str = ""):
        q = q.strip().lower()[:40]
        if not q:
            return {"results": []}
        hits = [d for d in app.state.drugs
                if q in d["brand"].lower() or any(q in a.lower() for a in d["aliases"])]
        hits.sort(key=lambda d: (not d["brand"].lower().startswith(q), d["brand"]))
        return {"results": [{"brand": d["brand"], "generic": d["generic"], "form": d["form"]}
                            for d in hits[:8]]}

    @app.post("/api/preview")
    def preview(body: PreviewRequest, request: Request):
        if not write_limit.allow(client_key(request)):
            _fail(429, "rate_limited", "too many requests, wait a minute")
        if body.language not in sentences.LANGUAGES or body.source not in SOURCES:
            _fail(422, "invalid_request", "unknown language or source")
        items = [clean_item(raw, n, app.state.drugs) for n, raw in enumerate(body.items, start=1)]
        if body.private:
            items = [make_private(it) for it in items]

        def pair(text_fn):
            return {"text": text_fn(body.language), "english": text_fn("en")}

        return {
            "opening": pair(lambda lang: sentences.opening_line(lang, body.source)),
            "medicines": [
                {"n": it["n"], "lines": [
                    {"text": t, "english": e}
                    for t, e in zip(sentences.medicine_lines(it, body.language),
                                    sentences.medicine_lines(it, "en"))]}
                for it in items
            ],
            "closing": pair(sentences.closing_line),
        }

    @app.post("/api/cards")
    def create_card(body: CardRequest, request: Request):
        if not write_limit.allow(client_key(request)):
            _fail(429, "rate_limited", "too many requests, wait a minute")
        if body.confirmed is not True:
            _fail(422, "not_confirmed", "the speaker has not confirmed this card")
        if body.language not in sentences.LANGUAGES:
            _fail(422, "invalid_request", "unknown language")
        if body.source not in SOURCES:
            _fail(422, "invalid_request", "unknown source")
        if body.handoff not in HANDOFFS:
            _fail(422, "invalid_request", "unknown hand-off")
        items = [clean_item(raw, n, app.state.drugs) for n, raw in enumerate(body.items, start=1)]
        problems = {n: p for n, p in ((it["n"], blocking_problems(it)) for it in items) if p}
        if problems:
            _fail(422, "unresolved_flags", f"unresolved items: {sorted(problems)}")
        label = clinic_label(body.clinic_label) if body.source == "clinician" else None
        repeat_of = body.repeat_of if body.repeat_of and app.state.store.get_card(body.repeat_of) else None
        source_text = body.source_text
        if body.private:
            items = [make_private(it) for it in items]
            source_text = ""
        card = app.state.store.create_card(
            language=body.language, source=body.source, private=body.private,
            handoff=body.handoff, source_text=source_text, items=items, reader_mode="rules",
            edits=body.edits, seconds_to_confirm=body.seconds_to_confirm,
            clinic_label=label, repeat_of=repeat_of)
        return {"id": card["id"], "short_code": card["short_code"],
                "url": f"{base_url(request)}/c/{card['id']}"}

    @app.get("/api/cards/{card_id}")
    def get_card(card_id: str):
        card = get_card_or_404(card_id)
        lang, items = card["language"], card["items"]
        return {
            "id": card["id"], "short_code": card["short_code"], "created_at": card["created_at"],
            "language": lang, "source": card["source"], "private": card["private"],
            "handoff": card["handoff"],
            "clinic_name": clinic_of(card),
            "opening": sentences.opening_line(lang, card["source"]),
            "closing": sentences.closing_line(lang),
            "items": items,
            "sentences": [{"n": it["n"], "lines": sentences.medicine_lines(it, lang)} for it in items],
            "check": check_questions(items, lang),
            "ui": {key: sentences.ui_text(key, lang) for key in ("right", "wrong", "no_voice")},
            "page": sentences.page_labels(lang),
            "source_text": card["source_text"],
            # Hosted audio per spoken line; None means the phone's own voice is used.
            "audio": ({line: f"/api/cards/{card['id']}/audio/{k}?v={app.state.voice.key(lang, line)[:12]}"
                       for k, line in enumerate(spoken_lines(card))}
                      if app.state.voice else None),
        }

    @app.get("/api/cards/{card_id}/qr.svg")
    def card_qr(card_id: str, request: Request):
        card = get_card_or_404(card_id)
        if card["handoff"] != "link":
            _fail(404, "not_found", "this card has no link")
        return Response(qr_svg(f"{base_url(request)}/c/{card['id']}"), media_type="image/svg+xml")

    @app.get("/api/cards/{card_id}/audio")
    def card_audio(card_id: str):
        get_card_or_404(card_id)
        if not app.state.voice:
            _fail(503, "key_not_set", "hosted voices: key not set")
        _fail(404, "not_found", "ask for one line: /audio/{index}")

    @app.get("/api/cards/{card_id}/audio/{index}")
    def card_audio_line(card_id: str, index: int, request: Request):
        card = get_card_or_404(card_id)
        if not app.state.voice:
            _fail(503, "key_not_set", "hosted voices: key not set")
        if not audio_limit.allow(client_key(request)):
            _fail(429, "rate_limited", "too many requests, wait a minute")
        lines = spoken_lines(card)
        if not 0 <= index < len(lines):
            _fail(404, "not_found", "no such line")
        try:
            audio = app.state.voice.audio(card["language"], lines[index])
        except VoiceUnavailable as exc:
            _fail(503, "tts_unavailable", str(exc))
        # Same index on the same card is always the same audio, so it can be cached by the browser.
        return Response(audio, media_type="audio/mpeg",
                        headers={"Cache-Control": "private, max-age=604800"})

    @app.post("/api/cards/{card_id}/events")
    def card_event(card_id: str, body: EventRequest, request: Request):
        if not write_limit.allow(client_key(request)):
            _fail(429, "rate_limited", "too many requests, wait a minute")
        card = get_card_or_404(card_id)
        if body.kind not in EVENT_KINDS:
            _fail(422, "invalid_request", "unknown event kind")
        if body.item_n is not None and body.item_n > len(card["items"]):
            _fail(422, "invalid_request", "unknown medicine number")
        app.state.store.add_event(card_id, body.kind, body.item_n, body.correct)
        return {"ok": True}

    api_v2.install(app, fail=_fail, rate_limiter=_RateLimiter, client_key=client_key)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
