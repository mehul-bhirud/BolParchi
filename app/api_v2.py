"""The /api/v2 routes for the phone app. The contract is docs/api/openapi.yaml."""
import hashlib
import hmac
import json
import secrets
from datetime import date as date_type, datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, model_validator

from app import stt as speech
from app import sweeper
from app.agent import language
from app.agent.turn import handle_turn
from app.domain import doses as dose_rules
from app.domain import schedule
from app.domain import stock as stock_rules
from app.sentences import LANGUAGES, display_name
from app.tts import VoiceUnavailable

API_VERSION = "2.0.0"
MAX_AUDIO_BYTES = 6 * 1024 * 1024
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_TURN_BODY_BYTES = 40 * 1024 * 1024
IMAGE_TYPES = ("image/jpeg", "image/png")
MAX_TURN_FILES = 8
MAX_TURN_IMAGES = 6
HH_MM = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"

Language = Literal["hi", "mr", "bn", "en"]
Clock = Annotated[str, StringConstraints(pattern=HH_MM)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(_Strict):
    role: Literal["patient", "guardian"]
    language: Language


class DeviceUpdate(_Strict):
    push_token: str | None = Field(default=None, max_length=200)
    language: Language | None = None

    @model_validator(mode="after")
    def _not_empty(self):
        if not self.model_fields_set:
            raise ValueError("nothing to update")
        return self


class SlotTimes(_Strict):
    morning: Clock
    afternoon: Clock
    evening: Clock
    night: Clock


class PatientUpdate(_Strict):
    language: Language | None = None
    slot_times: SlotTimes | None = None

    @model_validator(mode="after")
    def _not_empty(self):
        if not self.model_fields_set:
            raise ValueError("nothing to update")
        return self


class MedicineTimes(_Strict):
    morning: Clock | None = None
    afternoon: Clock | None = None
    evening: Clock | None = None
    night: Clock | None = None


class MedicineUpdate(_Strict):
    times: MedicineTimes

    @model_validator(mode="after")
    def _not_empty(self):
        if not self.times.model_fields_set:
            raise ValueError("nothing to update")
        return self


class PairRequest(_Strict):
    code: str = Field(pattern=r"^[0-9]{6}$")


class TurnContextIn(_Strict):
    event: Literal["press", "app_open", "notification", "image"]
    pending_id: str | None = Field(default=None, max_length=64)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def device_for(store, authorization):
    """The device a `Bearer` header names, else None."""
    parts = (authorization or "").split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return store.device_by_token_hash(_token_hash(parts[1].strip()))
    return None


def _utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _contract_item(item):
    """The item with `conflicts` as {field: {voice, photo}} and without `times` (served on the medicine)."""
    item = {k: v for k, v in item.items() if k != "times"}
    found = item.get("conflicts")
    if found is None or isinstance(found, dict):
        return item
    return {**item, "conflicts": {c["field"]: {"voice": c.get("voice"), "photo": c.get("photo")}
                                  for c in found}}


def _next_slot(rows, states, now, slot_times, tz):
    """The slot of the earliest pending dose that is due or upcoming, else of any pending one; None if none."""
    pending = [d for d in rows if d["status"] == "pending"]
    ahead = [d for d in pending if states[id(d)] in ("due", "upcoming")] or pending
    if not ahead:
        return None
    return min(ahead, key=lambda d: schedule.dose_datetime(d, slot_times, tz))["slot"]


def install(app, *, fail, rate_limiter, client_key):
    """Mount the router on `app`. The helpers come from app.main so errors and limits match the web API."""
    router = APIRouter(prefix="/api/v2")
    state = app.state
    register_limit, pair_limit = rate_limiter(10, 60), rate_limiter(20, 60)
    code_limit, turn_limit, audio_limit = rate_limiter(10, 60), rate_limiter(60, 60), rate_limiter(300, 60)

    def store():
        return state.store

    def auth(request: Request, authorization: str | None = Header(default=None)) -> dict:
        device = getattr(request.state, "device", None) or device_for(store(), authorization)
        if device is None:
            fail(401, "unauthorized", "missing or unknown device token")
        return device

    def patient_of(device: dict) -> dict | None:
        return store().get_patient(device["patient_id"]) if device["patient_id"] else None

    def linked_patient(device: dict) -> dict:
        patient = patient_of(device)
        if patient is None:
            fail(404, "not_paired", "this device has no linked patient")
        return patient

    def device_view(device: dict) -> dict:
        return {"id": device["id"], "role": device["role"], "language": device["language"],
                "patient_id": device["patient_id"], "has_push_token": bool(device["push_token"])}

    def patient_view(patient: dict) -> dict:
        now = state.ctx.clock.now()
        today = now.astimezone(schedule.zone(patient["tz"])).date()
        meds = [m for m in store().list_medicines(patient["id"]) if m["schedulable"]]
        slots = {slot for _, slot in schedule.doses_for_day(meds, today)}
        return {"id": patient["id"], "language": patient["language"], "tz": patient["tz"],
                "slot_times": patient["slot_times"],
                "active_slots": [s for s in schedule.SLOTS if s in slots]}

    def me_view(device: dict) -> dict:
        patient = patient_of(device)
        return {"device": device_view(device), "patient": patient_view(patient) if patient else None,
                "state_version": store().state_version(patient["id"]) if patient else 0}

    # ---------------------------------------------------------------- setup

    @router.get("/config")
    def config():
        s = state.settings
        return {"router": s.router, "stt": s.stt_mode, "ocr": s.ocr_provider,
                "tts": "sarvam" if s.hosted_tts else "device", "push": s.push_enabled,
                "languages": list(LANGUAGES), "api_version": API_VERSION}

    @router.post("/register", status_code=201)
    def register(body: RegisterRequest, request: Request):
        if not register_limit.allow(client_key(request)):
            fail(429, "rate_limited", "too many requests, wait a minute")
        patient_id = store().create_patient(body.language)["id"] if body.role == "patient" else None
        token = secrets.token_urlsafe(32)
        device = store().create_device(body.role, body.language, patient_id, _token_hash(token))
        return {"device_id": device["id"], "token": token, "role": body.role, "patient_id": patient_id}

    @router.get("/me")
    def me(device: dict = Depends(auth)):
        return me_view(device)

    @router.patch("/device")
    def update_device(body: DeviceUpdate, device: dict = Depends(auth)):
        changes = {k: getattr(body, k) for k in body.model_fields_set}
        if "language" in changes and changes["language"] is None:
            fail(422, "invalid_request", "language cannot be null")
        store().update_device(device["id"], **changes)
        return device_view({**device, **changes})

    @router.patch("/patient")
    def update_patient(body: PatientUpdate, device: dict = Depends(auth)):
        patient = patient_of(device)
        if patient is None:
            fail(403, "forbidden", "this device has no linked patient")
        changes = {}
        if body.language:
            changes["language"] = body.language
        if body.slot_times:
            changes["slot_times"] = body.slot_times.model_dump()
        store().update_patient(patient["id"], **changes)
        return patient_view(store().get_patient(patient["id"]))

    @router.post("/pairing-codes", status_code=201)
    def pairing_code(device: dict = Depends(auth)):
        if device["role"] != "patient" or not device["patient_id"]:
            fail(403, "forbidden", "only a patient device can create a pairing code")
        if not code_limit.allow(device["id"]):
            fail(429, "rate_limited", "too many requests, wait a minute")
        return store().new_pairing_code(device["patient_id"], state.ctx.clock.now())

    @router.post("/pair")
    def pair(body: PairRequest, request: Request, device: dict = Depends(auth)):
        if device["role"] != "guardian":
            fail(403, "forbidden", "only a guardian device can pair")
        if not pair_limit.allow(client_key(request)):
            fail(429, "rate_limited", "too many attempts, wait a minute")
        patient_id = store().use_pairing_code(body.code, state.ctx.clock.now())
        if patient_id is None:
            fail(404, "code_invalid", "the code is unknown, expired or already used")
        store().update_device(device["id"], patient_id=patient_id)
        return me_view({**device, "patient_id": patient_id})

    # ---------------------------------------------------------------- turn and audio

    def read_upload(upload: UploadFile | None, limit: int) -> bytes | None:
        if upload is None:
            return None
        data = upload.file.read(limit + 1)
        if len(data) > limit:
            fail(413, "too_large", "upload is too large")
        return data or None

    def transcript_of(device, patient, audio, typed):
        """The transcript, its source, a failure flag and Sarvam's (language, probability) if detected."""
        text = (typed or "").strip()
        failed = False
        if audio and state.settings.stt_mode == "sarvam":
            names = [m["brand"] for m in store().list_medicines(patient["id"]) if m["brand"]]
            # Try with language detection first; a failure retries once with the set language.
            for detect in ((True, False) if state.settings.auto_language else (False,)):
                try:
                    heard, code, prob = speech.transcribe_detect(
                        state.settings, audio, device["language"], names,
                        client=state.ctx.stt_client, detect=detect)
                    failed = False
                    if heard:
                        return heard, "sarvam", False, language.from_sarvam(code, prob)
                    break
                except speech.SttFailed:
                    failed = True
        return text, ("device" if text else "none"), failed, None

    @router.post("/turn", max_body_size=MAX_TURN_BODY_BYTES, form_limits={"max_files": MAX_TURN_FILES})
    def turn(background: BackgroundTasks, device: dict = Depends(auth), audio: UploadFile | None = File(default=None),
             transcript: str | None = Form(default=None), image: UploadFile | None = File(default=None),
             images: list[UploadFile] | None = File(default=None), context: str = Form(...)):
        if not turn_limit.allow(device["id"]):
            fail(429, "rate_limited", "too many requests, wait a minute")
        patient = patient_of(device)
        if patient is None:
            fail(403, "forbidden", "this device has no linked patient")
        try:
            ctx_in = TurnContextIn.model_validate(json.loads(context))
        except (ValueError, ValidationError):
            fail(422, "invalid_request", "context is not valid")
        if transcript is not None and len(transcript) > 2000:
            fail(422, "invalid_request", "transcript is too long")
        audio_bytes = read_upload(audio, MAX_AUDIO_BYTES)
        uploads = [u for u in [image, *(images or [])] if u is not None]
        if len(uploads) > MAX_TURN_IMAGES:
            fail(422, "invalid_request", f"send at most {MAX_TURN_IMAGES} images")
        photos = []
        for upload in uploads:
            data = read_upload(upload, MAX_IMAGE_BYTES)
            if data and upload.content_type not in IMAGE_TYPES:
                fail(422, "invalid_request", "image must be JPEG or PNG")
            if data:
                photos.append((data, upload.content_type))
        image_bytes = photos[0][0] if photos else None
        quiet = ctx_in.event in ("app_open", "notification")
        if not (audio_bytes or image_bytes or (transcript or "").strip() or quiet):
            fail(422, "invalid_request", "send audio, a transcript or an image")
        text, source, stt_failed, detected = transcript_of(device, patient, audio_bytes, transcript)
        if stt_failed and not text and not image_bytes:
            fail(502, "provider_failed", "speech to text failed and no transcript was sent")
        switch = language.decide(state.settings, device, patient, text, detected,
                                 answering=bool(ctx_in.pending_id))
        if switch:
            store().update_device(device["id"], language=switch)
            device = {**device, "language": switch}
        inputs = {"transcript": text, "event": ctx_in.event, "pending_id": ctx_in.pending_id,
                  "audio": audio_bytes, "image": image_bytes,
                  "mime": photos[0][1] if photos else None, "images": photos, "stt": source}
        result = handle_turn(state.ctx, device, patient, inputs, defer=background.add_task)
        return {**result, "language": device.get("language") or patient.get("language")}

    @router.get("/audio/{key}")
    def audio_line(key: str, device: dict = Depends(auth)):
        if not audio_limit.allow(device["id"]):
            fail(429, "rate_limited", "too many requests, wait a minute")
        line = store().spoken_get(key) if len(key) == 64 else None
        if line is None:
            fail(404, "not_found", "no such line")
        if state.voice is None:
            fail(404, "key_not_set", "hosted voice is not set up")
        try:
            data = state.voice.audio(line["language"], line["text"])
        except VoiceUnavailable as exc:
            fail(404, "voice_unavailable", str(exc))
        return Response(data, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=604800"})

    # ---------------------------------------------------------------- patient data

    def name_of(med: dict) -> str:
        return display_name({**med["item"], "name_heard": med["brand"] or med["item"].get("name_heard")})

    @router.get("/today")
    def today(on: date_type | None = Query(default=None, alias="date"), device: dict = Depends(auth)):
        patient = linked_patient(device)
        now = state.ctx.clock.now()
        local = now.astimezone(schedule.zone(patient["tz"])).date()
        day = on or local
        meds = {m["id"]: m for m in store().list_medicines(patient["id"], active_only=False)}
        if day <= local:
            rows = store().ensure_doses(patient["id"], day)
        else:
            rows = [{"medicine_id": mid, "slot": slot, "status": "pending", "dose_date": day.isoformat()}
                    for mid, slot in schedule.doses_for_day(
                        [m for m in meds.values() if m["active"] and m["schedulable"]], day)]
        for row in rows:
            row["times"] = (meds[row["medicine_id"]]["item"].get("times") if row["medicine_id"] in meds else None)
        st, tz = patient["slot_times"], patient["tz"]
        states = {id(d): dose_rules.slot_state([d], d["slot"], now, st, tz) for d in rows}
        next_slot = _next_slot(rows, states, now, st, tz) if day == local else None
        slots = []
        for slot in schedule.SLOTS:
            mine = [d for d in rows if d["slot"] == slot]
            slots.append({
                "slot": slot, "time": st.get(slot) or schedule.DEFAULT_SLOT_TIMES[slot],
                "state": dose_rules.slot_state(mine, slot, now, st, tz), "next": slot == next_slot,
                "doses": [{"medicine_id": d["medicine_id"], "name": name_of(meds[d["medicine_id"]]),
                           "strength": meds[d["medicine_id"]]["item"].get("strength"),
                           "time": schedule.own_time(d["times"], slot), "state": states[id(d)],
                           "passed": d["status"] == "pending" and schedule.dose_datetime(d, st, tz) < now}
                          for d in mine if d["medicine_id"] in meds]})
        return {"date": day.isoformat(), "slots": slots, "state_version": store().state_version(patient["id"])}

    @router.patch("/medicines/{medicine_id}")
    def update_medicine(medicine_id: str, body: MedicineUpdate, device: dict = Depends(auth)):
        patient = linked_patient(device)
        med = store().get_medicine(medicine_id)
        if med is None or med["patient_id"] != patient["id"] or not med["active"]:
            fail(404, "not_found", "no such medicine")
        changes = {slot: getattr(body.times, slot) for slot in body.times.model_fields_set}
        unused = [slot for slot in changes if slot not in schedule.item_slots(med["item"])]
        if unused:
            fail(422, "invalid_request", f"this medicine is not taken in the {unused[0]}")
        wrong = [slot for slot, at in changes.items() if at and schedule.period_of(at) != slot]
        if wrong:
            fail(422, "invalid_request", f"pick a time in the {wrong[0]}")
        return medicine_view(store().set_medicine_times(medicine_id, changes))

    def medicine_view(med: dict) -> dict:
        item = _contract_item(med["item"])
        countable = stock_rules.is_countable(item)
        units = store().stock_get(med["id"]) if countable else None
        added = countable and store().stock_added(med["id"])
        return {
            "id": med["id"], "brand": med["brand"], "generic": med["generic"],
            "schedulable": med["schedulable"], "as_needed": bool(item.get("as_needed")),
            "source": med["source"], "start_date": med["start_date"], "end_date": med["end_date"],
            "item": item, "times": med["item"].get("times") or {}, "units": units,
            "days_left": stock_rules.days_left(units, item) if units is not None and added else None,
            "countable": countable, "stock_added": added}

    @router.get("/medicines")
    def medicines(device: dict = Depends(auth)):
        patient = linked_patient(device)
        out = [medicine_view(m) for m in store().list_medicines(patient["id"])]
        return {"medicines": out, "state_version": store().state_version(patient["id"])}

    @router.get("/alerts")
    def alerts(since: str | None = None, device: dict = Depends(auth)):
        moment = None
        if since:
            try:
                moment = datetime.fromisoformat(since)
            except ValueError:
                fail(422, "invalid_request", "since is not a date-time")
            if moment.tzinfo is None:
                moment = moment.replace(tzinfo=timezone.utc)
        if not device["patient_id"]:
            return {"alerts": []}
        rows = store().list_alerts(device["patient_id"], moment)
        return {"alerts": [{"id": r["id"], "kind": r["kind"], "payload": r["payload"],
                            "created_at": r["created_at"], "delivered_at": r["delivered_at"]} for r in rows]}

    @router.post("/internal/sweep")
    def sweep(x_sweep_secret: str | None = Header(default=None)):
        secret = state.settings.sweep_secret
        if not secret or not hmac.compare_digest((x_sweep_secret or "").encode(), secret.encode()):
            fail(401, "unauthorized", "wrong or missing sweep secret")
        return sweeper.run_sweep(state.ctx, state.ctx.clock.now())

    app.include_router(router)
