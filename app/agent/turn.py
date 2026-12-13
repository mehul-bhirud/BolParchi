"""One conversational turn: pending answer, unconfirmed dose question, or intent handler."""
import hashlib
from concurrent.futures import ThreadPoolExecutor
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from app import ocr, pipeline, sweeper
from app.agent import answer, dictation_ai, facts as fact_store, memory, replies, rules, rx_questions, stock_ai, verify
from app.domain import doses as dose_rules
from app.domain import schedule, stock as stock_rules
from app.matching import match_item
from app.ocr import fusion
from app.reader import new_item

log = logging.getLogger(__name__)

PENDING_SECONDS = 300
FLOW_SECONDS = 900
# Questions that belong to adding medicines and their stock; nothing else is answered while one is open.
FLOW_KINDS = ("dictation", "photo_prescription", "rx_missing", "confirm_regimen", "stock_entry", "stock_units",
              "confirm_stock")
SAVE_KINDS = ("confirm_regimen", "confirm_stock")
STOCK_KINDS = ("stock_entry", "stock_units", "confirm_stock")
_DEFAULT_ASK = {"dictation": [("regimen.speak_now", {})], "photo_prescription": [("regimen.take_photo", {})],
                "stock_entry": [("stock.ask_home", {})]}
YES_NO_KINDS = ("retro", "confirm_dose", "confirm_regimen", "confirm_stock", "confirm_stop",
                "confirm_slot_time", "confirm_medicine_time", "offer_family")
DOSE_KINDS = ("retro", "confirm_dose")
ADHERENCE_DAYS = 7
WELL_PER_DAY = 2
URGENT_REPEAT = timedelta(minutes=10)
WORDS_MAX = 200


@dataclass
class TurnContext:
    """What a turn needs. `router` and `reader` are optional fakes; the clients are injected in tests."""
    store: object
    settings: object
    clock: object
    drugs: list
    voice: object = None
    reader: object = None
    router: object = None
    retro_snooze: set = field(default_factory=set)
    llm_client: object = None
    stt_client: object = None
    push_client: object = None
    ocr_client: object = None


def handle_turn(ctx, device, patient, inputs, defer=None) -> dict:
    """Run one turn and return the TurnResponse shape.

    `defer(fn)` runs the urgent push after the reply; without it, or on Vercel, the push runs inline."""
    return _Turn(ctx, device, patient, inputs, defer).run()


def _clean_words(text):
    """The transcript with control characters dropped, whitespace collapsed and cut to WORDS_MAX."""
    kept = "".join(c for c in text if c.isspace() or unicodedata.category(c) != "Cc")
    return " ".join(kept.split())[:WORDS_MAX].strip()


def _in_flow(pending):
    return bool(pending) and pending["kind"] in FLOW_KINDS


def _pending_id(patient_id, pending):
    raw = f"{patient_id}|{pending['kind']}|{pending['expires_at']}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


class _Turn:
    def __init__(self, ctx, device, patient, inputs, defer=None):
        self.ctx, self.store, self.device, self.inputs = ctx, ctx.store, device, inputs
        self.defer = defer
        self.pid = patient["id"]
        self.patient = patient
        self.role = device["role"]
        self.lang = device.get("language") or patient["language"]
        self.now = ctx.clock.now()
        self.tz, self.slot_times = patient["tz"], patient["slot_times"]
        self.today = self.now.astimezone(schedule.zone(self.tz)).date()
        self.text = (inputs.get("transcript") or "").strip()
        self.event = inputs.get("event") or "press"
        self.lines, self.reply_ids = [], []
        self.pending = None
        self.opened = False
        self.interrupting = False
        self.answered = False
        self.intent = "none"
        self.ocr_used = None
        # Set when the patient said yes to having a photo, so the phone opens the camera now.
        self.launch_camera = False
        self._dictation_read = {}
        self.meds = {m["id"]: m for m in self.store.list_medicines(self.pid, active_only=False)}

    # ------------------------------------------------------------ plumbing

    def say(self, reply_id, **fields):
        self.reply_ids.append(reply_id)
        for text in replies.build(reply_id, self.lang, **fields):
            self.lines.append(("fact", text))

    def item(self, medicine_id):
        return self.meds[medicine_id]["item"]

    def items_of(self, dose_rows):
        """One item per medicine; an item gets `at_time` when it has its own time for that dose's slot."""
        seen, out = set(), []
        for d in dose_rows:
            if d["medicine_id"] not in seen and d["medicine_id"] in self.meds:
                seen.add(d["medicine_id"])
                out.append(self._timed(d["medicine_id"], d["slot"]))
        return out

    def _timed(self, medicine_id, slot):
        item = self.item(medicine_id)
        at = schedule.own_time(item.get("times"), slot)
        return {**item, "at_time": at} if at else item

    def open_pending(self, kind, payload, ask=None):
        """Store the question. `ask` is [(reply_id, fields)], kept so the question can be asked again."""
        extra = {"device_id": self.device["id"]}
        ask = ask or _DEFAULT_ASK.get(kind)
        if ask:
            extra["ask"] = [[rid, fields] for rid, fields in ask]
        self.opened = True
        seconds = FLOW_SECONDS if kind in FLOW_KINDS else PENDING_SECONDS
        self.store.pending_put(self.pid, kind, {**payload, **extra}, self.now + timedelta(seconds=seconds))

    def _owns(self, pending):
        """True when this device opened the pending action (older rows count as the patient's)."""
        owner = pending["payload"].get("device_id")
        return owner == self.device["id"] if owner else self.role == "patient"

    def claim(self, mark=None):
        """True for the one caller that removes the open pending action. `mark` drops lines built so far on failure."""
        row = self.pending
        if row and self.store.pending_clear(self.pid, row["kind"], row["expires_at"]):
            return True
        if mark:
            del self.lines[mark[0]:], self.reply_ids[mark[1]:]
        self.say("confirm.expired")
        return False

    def doses(self, start, end):
        return self.store.list_doses(self.pid, start, end)

    def pending_doses(self):
        for day in (self.today - timedelta(days=1), self.today):
            self.store.ensure_doses(self.pid, day)
        rows = self.doses(self.today - timedelta(days=1), self.today)
        return [d for d in rows if d["status"] == "pending"]

    # ------------------------------------------------------------ main order

    def run(self):
        pending = self.pending = self.store.pending_get(self.pid, self.now)
        if self.event == "app_open":
            self.ctx.retro_snooze.discard(self.pid)
        foreign = bool(pending) and not self._owns(pending)
        urgent = rules.urgent_kind(rules.tokens(self.text)) if self.role == "patient" and self.text else None
        if urgent and pending and (foreign or self._urgent_over(pending)):
            # Urgent words go out at once, even over an open question; the question stays open.
            self.intent = "notify_guardian"
            self._notify_guardian({"kind": urgent}, "notify_guardian")
            if not foreign and _in_flow(pending):
                self._reask(pending)
        elif pending and not foreign and self._stale(pending):
            self.intent = "stale_pending"
            self.say("confirm.expired")
        elif foreign and self.text and self._answering():
            self.intent = "not_allowed"
            self.say("not_allowed")
        elif pending and not foreign:
            self.intent = "resolve_" + pending["kind"]
            self._resolve(pending)
        elif not urgent and self._ask_retro():
            self.intent = "retro_ask"
        elif self._bare_yes():
            self.intent = "stale_yes"
            self.say("confirm.expired")
        elif self.text:
            self._route()
        elif self.event == "notification" and self.role == "patient":
            # A tapped reminder says what to take, which is what its text promises.
            self.intent = "what_now"
            self._what_now({}, "what_now")
        elif self.event in ("app_open", "notification"):
            self.intent = "none"
        else:
            self.intent = "not_understood"
            self.say("not_understood")
        if self.text and self.lines:
            reply = " ".join(text for _, text in self.lines)
            # The action already happened, so a memory failure must not break the reply.
            try:
                memory.remember(self.store, self.pid, self.device["id"], self.role, self.text, reply,
                                self.intent, self.now)
            except Exception as e:
                log.warning("memory write failed: %s", e)
        return self._response()

    def _stale(self, pending):
        given = (self.inputs.get("pending_id") or "")
        return bool(given) and given != _pending_id(self.pid, pending)

    def _answering(self):
        return rules.yes_no(self.text, self.lang) != "unclear" or rules.is_cancel(self.text, self.lang)

    def _bare_yes(self):
        """A yes with no request in it, so there is nothing to route."""
        if not self.text or rules.yes_no(self.text, self.lang) != "yes":
            return False
        return rules.route(self.text, self.lang, self.role, []).get("tool") == "not_understood"

    def _foreign_pending_open(self):
        return bool(self.pending and not self._owns(self.pending))

    def _urgent_over(self, pending):
        """Urgent words beat any open question, except a dictation that names a medicine."""
        return pending["kind"] != "dictation" or not self._read_dictation()

    def _signals(self):
        medicines = [m for m in self.meds.values() if m["active"]]
        return rules.signals(self.text, self.lang, self.role, medicines)

    def _off_topic(self):
        """True when the speech is a question or another request rather than an answer."""
        if not self.text:
            return False
        sig = self._signals()
        return bool(sig["weak"]["question"] or sig["route"]["tool"] != "not_understood")

    def _is_question(self):
        """True when the speech is a question, so its numbers are not a count."""
        return bool(self.text and self._signals()["weak"]["question"])

    def _reask(self, pending):
        """Say the open step's question again."""
        asks = pending["payload"].get("ask") or _DEFAULT_ASK.get(pending["kind"]) or [["confirm.ask_again", {}]]
        for reply_id, fields in asks:
            self.say(reply_id, **fields)

    def _hold(self, pending):
        """Keep the patient in the flow: a question or request gets a short hold line and the question again."""
        if not self._off_topic():
            return self.say("confirm.ask_again")
        self.say("flow.hold")
        self._reask(pending)

    def _holds_step(self, pending):
        """True when speech that is no answer to a dictation or photo step should be held."""
        if not self.text or not self._off_topic():
            return False
        if pending["kind"] == "dictation":
            return not self._read_dictation()
        if pending["kind"] == "photo_prescription":
            return (not self.inputs.get("image") and rules.yes_no(self.text, self.lang) == "unclear"
                    and not rules.is_skip(self.text, self.lang))
        return False

    def _response(self):
        out_lines = []
        for kind, text in self.lines:
            out_lines.append(self._line(kind, text))
        voice = self.ctx.voice
        if voice is not None and self.ctx.settings.hosted_tts:
            for line in out_lines:
                voice.prewarm(line["language"], line["text"])
        pending = self.store.pending_get(self.pid, self.now)
        action = {"type": "none", "camera_kind": None, "pending_id": None}
        if pending and self._owns(pending):
            action["pending_id"] = _pending_id(self.pid, pending)
            kind = pending["kind"]
            if kind == "dictation":
                action["type"] = "start_dictation"
            elif kind == "photo_prescription" and not self.launch_camera:
                # Ask first; the phone listens and shows Camera and Upload buttons.
                action["type"] = "ask_photo"
                action["camera_kind"] = "prescription"
            elif kind == "stock_entry":
                action["type"] = "ask_stock"
                action["camera_kind"] = "pack"
            elif kind in ("photo_prescription", "photo_pack"):
                action["type"] = "open_camera"
                action["camera_kind"] = "prescription" if kind == "photo_prescription" else "pack"
            else:
                action["type"] = "confirm"
        stt = self.inputs.get("stt") or ("device" if self.text else "none")
        return {
            "lines": out_lines, "action": action,
            "state_version": self.store.state_version(self.pid),
            "debug": {"intent": self.intent, "router": self.ctx.settings.router, "stt": stt,
                      "ocr": self.ocr_used, "reply_ids": self.reply_ids},
        }

    def _line(self, kind, text):
        key = hashlib.sha256(f"{self.lang}|{text}".encode()).hexdigest()
        self.store.spoken_put(key, self.lang, text)
        line = {"key": key, "kind": kind, "language": self.lang, "text": text}
        if self.ctx.settings.hosted_tts:
            line["audio_url"] = f"/api/v2/audio/{key}"
        return line

    # ------------------------------------------------------------ pending answers

    def _resolve(self, pending):
        kind, payload = pending["kind"], pending["payload"]
        if self.text and rules.is_cancel(self.text, self.lang):
            return self._cancel(kind)
        if self._holds_step(pending):
            return self._hold(pending)
        if kind in YES_NO_KINDS:
            save = kind in SAVE_KINDS
            answer = rules.yes_no(self.text, self.lang, save=save)
            if (kind == "confirm_regimen" and answer in ("yes", "no")
                    and not rules.bare_answer(self.text, self.lang, save=save) and self._revise(payload)):
                return
            if kind == "confirm_regimen" and answer == "no" and self.ctx.settings.openrouter_api_key:
                return self._ask_change(payload)
            if answer == "unclear":
                if kind == "confirm_regimen" and self._revise(payload):
                    return
                if _in_flow(pending):
                    return self._hold(pending)
                if self._interrupt(payload):
                    return
                return self.say("confirm.ask_again")
            return self._answer(kind, payload, answer == "yes")
        handler = {"dictation": self._dictation, "photo_prescription": self._photo_prescription,
                   "medicine_time_slot": self._medicine_time_slot, "medicine_time_med": self._medicine_time_med,
                   "rx_missing": self._rx_missing, "photo_pack": self._photo_pack, "units": self._units,
                   "stock_entry": self._stock_entry, "stock_units": self._stock_units}[kind]
        handler(payload)

    def _ask_change(self, payload):
        """With a model key, a plain no keeps the list and asks what to change; cancel is the way out."""
        if self.claim():
            self.open_pending("confirm_regimen", {"items": payload["items"]},
                              ask=[("regimen.what_to_change", {})])
            self.say("regimen.what_to_change")

    def _revise(self, payload):
        """Apply a spoken correction to the list and read it back; False when it was not a correction."""
        if not (self.text and self.ctx.settings.openrouter_api_key):
            return False
        items = dictation_ai.revise(self.ctx.settings, payload["items"], self.text, self.ctx.drugs,
                                     client=self.ctx.llm_client)
        if not items:
            return False
        mark = (len(self.lines), len(self.reply_ids))
        self._readback_lines(items)
        if self.claim(mark):
            self.open_pending("confirm_regimen", {"items": items}, ask=[("regimen.confirm_prompt", {})])
        return True

    def _interrupt(self, payload):
        """Answer a question or request put in the way of a yes/no, then ask the open question again."""
        if not self.text:
            return False
        medicines = [m for m in self.meds.values() if m["active"]]
        sig = rules.signals(self.text, self.lang, self.role, medicines)
        if not (sig["weak"]["question"] or sig["route"]["tool"] != "not_understood"):
            return False
        mark = (len(self.lines), len(self.reply_ids))
        self.interrupting = True
        try:
            self._route()
        finally:
            self.interrupting = False
        if not self.answered and self.intent in ("ask_again", "not_understood"):
            del self.lines[mark[0]:], self.reply_ids[mark[1]:]
            return False
        for reply_id, fields in payload.get("ask") or [["confirm.ask_again", {}]]:
            self.say(reply_id, **fields)
        return True

    def _cancel(self, kind):
        if not self.claim():
            return
        if kind == "retro":
            self.ctx.retro_snooze.add(self.pid)
            return self.say("dose.nothing_pending")
        self.say("stock.skipped" if kind in STOCK_KINDS else "regimen.cancelled")

    def _answer(self, kind, payload, yes):
        if not self.claim():
            return
        if kind in DOSE_KINDS:
            return self._apply_dose_answer(payload, yes)
        if kind == "confirm_stock" and not yes:
            return self._ask_home_again(payload)
        if not yes:
            return self.say("regimen.cancelled")
        if kind == "confirm_regimen":
            return self._save_regimen(payload)
        if kind == "confirm_stock":
            return self._save_stock(payload)
        if kind == "confirm_slot_time":
            return self._save_slot_time(payload)
        if kind == "confirm_medicine_time":
            return self._save_medicine_time(payload)
        if kind == "offer_family":
            return self._notify_guardian({"kind": "need_help", "words": payload["words"]}, "notify_guardian")
        medicine_id = payload["medicine_id"]
        self.store.deactivate_medicine(medicine_id, self.now)
        self.say("stop.done", item=self.item(medicine_id))

    # ------------------------------------------------------------ doses

    def _apply_dose_answer(self, payload, yes):
        rows = [d for d in self.doses(schedule.as_date(payload["day"]), schedule.as_date(payload["day"]))
                if d["id"] in payload["dose_ids"] and d["status"] == "pending"]
        for dose in rows:
            self.store.set_dose_status(dose["id"], "taken" if yes else "missed", self.now, "voice")
            item = self.item(dose["medicine_id"])
            if yes and stock_rules.is_countable(item):
                self.store.stock_change(dose["medicine_id"], -float(item.get("amount") or 0), "dose", self.now)
        self.say("dose.logged" if yes else "dose.not_taken")

    def _ask_dose(self, kind, group, reply_id, **fields):
        fields = {"items": self.items_of(group), **fields}
        self.open_pending(kind, {"dose_ids": [d["id"] for d in group], "day": group[0]["dose_date"],
                                 "slot": group[0]["slot"]}, ask=[(reply_id, fields)])
        self.say(reply_id, **fields)

    def _group(self, rows):
        """Doses sharing the earliest (date, slot) among `rows`."""
        if not rows:
            return []
        first = min(rows, key=lambda d: schedule.dose_datetime(d, self.slot_times, self.tz))
        return [d for d in rows if (d["dose_date"], d["slot"]) == (first["dose_date"], first["slot"])]

    def _ask_retro(self):
        if self.role != "patient" or self.event not in ("press", "app_open") or self.pending:
            return False
        if self.pid in self.ctx.retro_snooze:
            return False
        old = dose_rules.unconfirmed(self.pending_doses(), self.now, self.slot_times, self.tz)
        group = self._group(old)
        if not group:
            return False
        self._ask_dose("retro", group, "dose.ask_retro", slot=group[0]["slot"])
        return True

    # ------------------------------------------------------------ intents

    def _route(self):
        medicines = [m for m in self.meds.values() if m["active"]]
        if self.ctx.router or self.ctx.settings.router != "llm":
            choice = (self.ctx.router or rules.route)(self.text, self.lang, self.role, medicines)
            return self._run_action(choice["tool"], choice.get("args") or {})
        sig = rules.signals(self.text, self.lang, self.role, medicines)
        if rules.rules_only(sig):
            return self._run_action(sig["route"]["tool"], sig["route"].get("args") or {})
        mem = memory.recall(self.store, self.pid, self.device["id"], self.now, sig)
        facts = self._facts_for(medicines)
        result = answer.answer(self.ctx.settings, self.text, self.role, self.lang, medicines, sig, mem, facts,
                               client=self.ctx.llm_client, context=self._context(medicines))
        checked = verify.verify(result, medicines, facts, self.text, self.lang, role=self.role, memory=mem,
                                signals=sig, drugs=self.ctx.drugs)
        self._speak(checked, mem)

    def _facts_for(self, medicines):
        """Allowed fact ids per active medicine that has a stored facts entry."""
        out = {}
        for m in medicines:
            generic = fact_store.generic_of(m, self.ctx.drugs)
            if generic:
                out[m["id"]] = fact_store.ids_for([generic])
        return out

    def _context(self, medicines):
        """Stock days and today's slots per medicine, for the model prompt."""
        days = {}
        for m in medicines:
            units = self.store.stock_get(m["id"])
            if units is not None and self.store.stock_added(m["id"]):
                days[m["id"]] = stock_rules.days_left(units, m["item"])
        due = [m for m in medicines if m["schedulable"]]
        today = {slot: [mid for mid, s in schedule.doses_for_day(due, self.today) if s == slot]
                 for slot in schedule.SLOTS}
        return {"stock_days": days, "today": today}

    def _run_action(self, tool, args):
        if tool not in _HANDLERS:
            tool = "not_understood"
        elif not rules.allowed(self.role, tool):
            tool = "not_allowed"
        elif (tool in _OPENS_PENDING or tool == "log_dose") and self._foreign_pending_open():
            tool = "not_allowed"
        elif self.interrupting and (tool in _OPENS_PENDING or tool == "log_dose"):
            tool = "ask_again"
        self.intent = tool
        getattr(self, _HANDLERS[tool])(args, tool)

    def _speak(self, checked, mem):
        """Run the checked action, then put stored facts before its lines and any filtered free text after."""
        action = checked["action"]
        mark = (len(self.lines), len(self.reply_ids))
        self.opened = False
        self.intent = "answer"
        if action:
            self._run_action(action["tool"], _args_of(action))
        said = self.reply_ids[mark[1]:]
        nothing = bool(said) and set(said) <= _NOTHING
        solo = self.opened or self.interrupting or self._foreign_pending_open() or self.role != "patient"
        if bool(said) and not nothing:
            # The action gave a real answer, so no doctor, family or which-medicine line.
            checked = {**checked, "ask_doctor": False, "offer_family": False}
            fixed = []
        elif (checked["ask_doctor"] and mem["needs_context"] and not checked["medicine_refs"]
              and not (action or {}).get("medicine_ids")):
            checked = {**checked, "ask_doctor": False, "offer_family": False}
            fixed = ["answer.which_medicine"]
        else:
            if solo:
                checked = {**checked, "offer_family": False}
            fixed = [r for r, on in (("answer.ask_doctor", checked["ask_doctor"]),
                                     ("answer.offer_family", checked["offer_family"])) if on]
        spoken = verify.render(checked, self.lang, quiet=self.opened or nothing)
        if self.interrupting and spoken and said == ["confirm.ask_again"]:
            # The re-asked question follows, so the held-request line would double the prompt.
            del self.lines[mark[0]:], self.reply_ids[mark[1]:]
        front = [t for k, t in spoken if k == "fact"]
        back = [t for k, t in spoken if k == "chat"]
        if fixed == ["answer.which_medicine"]:
            front = [t for r in fixed for t in replies.build(r, self.lang)]
        if front and nothing:
            del self.lines[mark[0]:], self.reply_ids[mark[1]:]
            self.intent = "answer"
        self.lines[mark[0]:mark[0]] = [("fact", t) for t in front]
        self.reply_ids[mark[1]:mark[1]] = list(checked["fact_ids"]) + fixed
        self.lines.extend(("chat", t) for t in back)
        self.answered = bool(front)
        if not self.lines[mark[0]:]:
            self.intent = "not_understood"
            self.say("not_understood")
        if checked["offer_family"]:
            self.open_pending("offer_family", {"words": _clean_words(self.text)},
                              ask=[("answer.offer_family", {})])

    def _say_again(self, args, tool):
        self.say("confirm.ask_again")

    def _say_only(self, args, tool):
        self.say(tool)

    def _what_now(self, args, tool):
        due = dose_rules.window_doses(self.pending_doses(), self.now, self.slot_times, self.tz)
        active = [m for m in self.meds.values() if m["active"] and m["schedulable"]]
        entries = [(day, slot, self.item(mid).get("times"), mid)
                   for day in (self.today, self.today + timedelta(days=1))
                   for mid, slot in schedule.doses_for_day(active, day)]
        if due:
            self.say("what_now.due", items=self.items_of(due))
            # Then the dose after these, so "and after that?" is already answered.
            last = max(schedule.dose_datetime(d, self.slot_times, self.tz) for d in due)
            then = dose_rules.next_doses(max(last, self.now), entries, self.slot_times, self.tz)
            if then:
                self.say("what_now.then", slot=then[1], items=[self._timed(mid, then[1]) for mid in then[2]])
            return
        found = dose_rules.next_doses(self.now, entries, self.slot_times, self.tz)
        if found and self.text and rules.asks_after_that(rules.tokens(self.text)):
            after = max(schedule.slot_datetime(found[0], found[1], self.slot_times, self.tz, self.item(mid).get("times"))
                        for mid in found[2])
            found = dose_rules.next_doses(after, entries, self.slot_times, self.tz) or found
        if not found:
            return self.say("what_now.nothing_today")
        _, slot, ids = found
        self.say("what_now.next", slot=slot, items=[self._timed(mid, slot) for mid in ids])

    def _day_schedule(self, args, tool):
        only = args.get("slot")
        if not only:
            # Patients want the next dose, not the whole day read out.
            return self._what_now(args, tool)
        rows = self.store.ensure_doses(self.pid, self.today)
        for slot in (only,):
            mine = [d for d in rows if d["slot"] == slot and d["status"] != "skipped"]
            self.say("day.slot", slot=slot, items=self.items_of(mine))

    def _log_dose(self, args, tool):
        pending = self.pending_doses()
        slot = args.get("slot")
        ids = args.get("medicine_ids")
        if slot:
            pool = [d for d in pending if d["slot"] == slot and
                    -dose_rules.WINDOW_BEFORE <= self.now - schedule.dose_datetime(d, self.slot_times, self.tz)
                    < dose_rules.RETRO_LIMIT]
            if pool:
                latest = max(pool, key=lambda d: schedule.dose_datetime(d, self.slot_times, self.tz))
                pool = [d for d in pool if d["dose_date"] == latest["dose_date"]]
        else:
            pool = dose_rules.window_doses(pending, self.now, self.slot_times, self.tz)
        if ids:
            pool = [d for d in pool if d["medicine_id"] in ids]
        group = self._group(pool)
        if not group:
            return self.say("dose.nothing_pending")
        self._ask_dose("confirm_dose", group, "dose.confirm_prompt")

    def _stock_status(self, args, tool):
        entries = []
        for m in self.meds.values():
            if not m["active"]:
                continue
            units = self.store.stock_get(m["id"])
            if units is not None and not self.store.stock_added(m["id"]):
                entries.append({"item": m["item"], "days": None, "unknown": True})
                continue
            days = stock_rules.days_left(units, m["item"]) if units is not None else None
            entries.append({"item": m["item"], "days": days})
        self.say("stock.status", entries=entries)

    def _adherence_summary(self, args, tool):
        rows = self.doses(self.today - timedelta(days=ADHERENCE_DAYS - 1), self.today)
        taken = sum(1 for d in rows if d["status"] == "taken")
        missed = sum(1 for d in rows if d["status"] == "missed")
        unconfirmed = sum(1 for d in rows if d["status"] == "pending" and
                          (self.now - schedule.dose_datetime(d, self.slot_times, self.tz)) > dose_rules.WINDOW_AFTER)
        self.say("adherence.summary", days=ADHERENCE_DAYS, taken=taken, missed=missed,
                 not_confirmed=unconfirmed)

    def _notify_guardian(self, args, tool):
        kind = args.get("kind")
        if kind not in rules.MESSAGE_KINDS:
            return self.say("notify.ask_what")
        if kind == "doing_well" and self._well_today() >= WELL_PER_DAY:
            return self.say("notify.well_limit")
        if kind != "doing_well" and self._sent_recently(kind):
            return self.say("notify.already_sent")
        payload = {"urgent": kind != "doing_well"}
        if kind != "doing_well":
            payload["words"] = _clean_words(args.get("words") or self.text)
        if kind == "medicine_out":
            self._medicine_out(payload)
        self.store.add_alert(self.pid, kind, payload, self.now)
        if self.defer is not None and not self.ctx.settings.on_vercel:
            self.defer(self._push_now)
        else:
            self._push_now()
        self.say("notify.well_sent" if kind == "doing_well" else "notify.urgent_sent")

    def _push_now(self):
        try:
            sweeper.send_pushes(self.ctx, self.patient, self.now)
        except Exception:
            log.exception("immediate push failed")

    def _recent_alerts(self, since):
        return self.store.list_alerts(self.pid, since)

    def _well_today(self):
        """doing_well alerts already stored on this local calendar day."""
        zone = schedule.zone(self.tz)
        return sum(1 for a in self._recent_alerts(self.now - timedelta(days=2))
                   if a["kind"] == "doing_well"
                   and datetime.fromisoformat(a["created_at"]).astimezone(zone).date() == self.today)

    def _sent_recently(self, kind):
        """True when an alert of this kind was stored in the last URGENT_REPEAT."""
        same = (kind, "patient_request") if kind == "need_help" else (kind,)
        return any(a["kind"] in same for a in self._recent_alerts(self.now - URGENT_REPEAT))

    def _medicine_out(self, payload):
        """Name the one active medicine said and zero its counted stock."""
        active = [m for m in self.meds.values() if m["active"]]
        mid = rules._named_medicine(rules.tokens(self.text), active)
        if mid is None:
            return
        payload["medicine_id"] = mid
        units = self.store.stock_get(mid)
        if stock_rules.is_countable(self.item(mid)) and units and units > 0:
            self.store.stock_change(mid, -units, "patient_out", self.now)

    def _set_slot_time(self, args, tool):
        slot, time = args.get("slot"), str(args.get("time") or "")
        if rules._time_args(rules.tokens(self.text)) != {"slot": slot, "time": time}:
            time = ""
        try:
            hour, minute = (int(p) for p in time.split(":"))
            valid = slot in schedule.SLOTS and 0 <= hour <= 23 and 0 <= minute <= 59
        except ValueError:
            valid = False
        if not valid:
            self.intent = "not_understood"
            return self.say("not_understood")
        time = f"{hour:02d}:{minute:02d}"
        fields = {"slot": slot, "time": time}
        self.open_pending("confirm_slot_time", fields, ask=[("slot.confirm_prompt", fields)])
        self.say("slot.confirm_prompt", **fields)

    def _save_slot_time(self, payload):
        times = {**self.patient["slot_times"], payload["slot"]: payload["time"]}
        self.store.update_patient(self.pid, slot_times=times)
        self.say("slot.time_changed", slot=payload["slot"], time=payload["time"])

    def _set_medicine_time(self, args, tool):
        medicines = [m for m in self.meds.values() if m["active"]]
        toks = rules.tokens(self.text)
        heard = rules.medicine_time_args(toks, medicines, self.text) or rules.unnamed_time_args(toks, medicines, self.text)
        plain = not rules.spoke_am_pm(toks)
        timed = [m for m in medicines if m["schedulable"]]
        if heard and not heard["medicine_ids"] and len(timed) > 1:
            # A time was clearly said but no medicine name was heard: ask which one rather than give up.
            fields = {"items": [m["item"] for m in timed]}
            self.open_pending("medicine_time_med", {**heard, "plain": plain}, ask=[("medicine_time.which_med", fields)])
            return self.say("medicine_time.which_med", **fields)
        if heard and not heard["medicine_ids"] and timed:
            heard = {**heard, "medicine_ids": [timed[0]["id"]]}
        ids = args.get("medicine_ids") or []
        # Time and period always come from the words heard; a two-period medicine without one asks which.
        med = self.meds.get(heard["medicine_ids"][0]) if heard and (not ids or ids == heard["medicine_ids"]) else None
        self._time_for(med, heard["slot"] if heard else None, heard["time"] if heard else None, plain)

    def _medicine_time_med(self, payload):
        """The answer to 'which medicine is this time for': a named medicine goes on to the period check."""
        mid = rules.named_medicine(rules.tokens(self.text), [m for m in self.meds.values() if m["active"]])
        if mid is None:
            return self._hold(self.pending) if self._off_topic() else self._reask(self.pending)
        if self.claim():
            self._time_for(self.meds[mid], payload.get("slot"), payload["time"], payload.get("plain", False))

    def _time_for(self, med, said, time, plain):
        """Fit a heard time to this medicine's periods: confirm one, ask which of two, or say why not."""
        slots = schedule.item_slots(med["item"]) if med else []
        if not slots or not time or (said and said not in slots):
            self.intent = "not_understood"
            return self.say("not_understood")
        heard = {"slot": said}
        fits = schedule.fit_times(time, plain, heard["slot"], slots)
        if len(fits) == 1:
            return self._ask_medicine_time(med, *fits[0])
        if not fits:
            return self._outside_period(med, time, plain, heard["slot"])
        self.open_pending("medicine_time_slot", {"medicine_id": med["id"], "time": time, "plain": plain},
                          ask=[("medicine_time.which_slot", {"item": med["item"]})])
        self.say("medicine_time.which_slot", item=med["item"])

    def _outside_period(self, med, time, plain, said=None):
        """A time outside the period said, or outside every period this medicine uses: say so, save nothing."""
        heard = schedule.fit_times(time, plain, None, list(schedule.SLOTS))
        at = heard[-1][1] if heard else time
        self.intent = "medicine_time_outside"
        if said:
            return self.say("medicine_time.not_in_slot", slot=said, period=schedule.period_of(at), time=at)
        self.say("medicine_time.outside", item=med["item"], slot=schedule.period_of(at), time=at)

    def _ask_medicine_time(self, med, slot, time):
        fields = {"item": med["item"], "slot": slot, "time": time}
        self.open_pending("confirm_medicine_time", {"medicine_id": med["id"], "slot": slot, "time": time},
                          ask=[("medicine_time.confirm_prompt", fields)])
        self.say("medicine_time.confirm_prompt", **fields)

    def _medicine_time_slot(self, payload):
        """The answer to 'which time of day': a period this medicine uses leads to the yes/no."""
        med = self.meds.get(payload["medicine_id"])
        said = rules.slots_in(rules.tokens(self.text))
        if not med or not med["active"]:
            if self.claim():
                self.say("not_understood")
            return
        if len(said) != 1 or said[0] not in schedule.item_slots(med["item"]):
            return self._hold(self.pending) if self._off_topic() else self._reask(self.pending)
        if self.claim():
            fits = schedule.fit_times(payload["time"], payload.get("plain", False), said[0], [said[0]])
            if fits:
                return self._ask_medicine_time(med, *fits[0])
            self._outside_period(med, payload["time"], payload.get("plain", False), said[0])

    def _save_medicine_time(self, payload):
        med = self.meds.get(payload["medicine_id"])
        if not med or not med["active"] or payload["slot"] not in schedule.item_slots(med["item"]):
            return self.say("not_understood")
        saved = self.store.set_medicine_times(med["id"], {payload["slot"]: payload["time"]})
        self.say("medicine_time.changed", item=saved["item"], slot=payload["slot"], time=payload["time"])

    def _stop_medicine(self, args, tool):
        med = self.meds.get(args.get("medicine_id"))
        if not med or not med["active"]:
            self.intent = "not_understood"
            return self.say("not_understood")
        self.open_pending("confirm_stop", {"medicine_id": med["id"]},
                          ask=[("stop.confirm_prompt", {"item": med["item"]})])
        self.say("stop.confirm_prompt", item=med["item"])

    def _start_prescription(self, args, tool):
        # Medicines named in the opening sentence count as the dictation, so nothing is said twice.
        items = self._read_dictation(ai_only=True)
        if items:
            self._store_recording()
            self.open_pending("photo_prescription", {"voice_items": items})
            return self.say("regimen.take_photo")
        self.open_pending("dictation", {})
        self.say("regimen.speak_now")

    def _read_dictation(self, ai_only=False):
        """Medicine items from the speech, read once per turn however many steps ask."""
        if ai_only not in self._dictation_read:
            self._dictation_read[ai_only] = self._read_dictation_once(ai_only)
        return self._dictation_read[ai_only]

    def _read_dictation_once(self, ai_only):
        """Medicine items from the speech: the agent model when keyed, else the rules reader."""
        items = dictation_ai.read(self.ctx.settings, self.text, self.ctx.drugs, client=self.ctx.llm_client)
        if items:
            # Skipping the dictation step needs at least one name that matches the drug list.
            return items if not ai_only or any(i.get("name_matched") for i in items) else []
        if ai_only:
            return []
        return pipeline.read_text(self.text, self.ctx.drugs)["items"]

    def _start_add_stock(self, args, tool):
        ids = [m["id"] for m in self.meds.values() if m["active"] and stock_rules.is_countable(m["item"])]
        if not ids:
            return self.say("stock.status", entries=[])
        # Asked for by the patient, so the counts they say are added to what is there.
        self._open_stock_entry(ids, add=True)

    # ------------------------------------------------------------ prescription flow

    def _dictation(self, payload):
        if not self.text:
            return self.say("regimen.speak_now")
        items = self._read_dictation()
        if not items:
            return self.say("regimen.speak_now")
        if not self.claim():
            return
        self._store_recording()
        self.open_pending("photo_prescription", {"voice_items": items})
        self.say("regimen.take_photo")

    def _store_recording(self):
        audio = self.inputs.get("audio")
        if not audio:
            return
        folder = Path(self.ctx.settings.data_dir) / "recordings" / self.pid
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{self.now.strftime('%Y%m%dT%H%M%S')}.wav"
        path.write_bytes(audio)
        self.store.add_recording(self.pid, str(path), self.text, self.now)

    def _photo_prescription(self, payload):
        voice_items = payload["voice_items"]
        if self.inputs.get("image"):
            photo = self._read("prescription")
            if photo is None:
                return
            medicines = photo["medicines"]
        elif self.text and (rules.is_skip(self.text, self.lang) or rules.yes_no(self.text, self.lang) == "no"):
            medicines = None
        elif self.text and rules.yes_no(self.text, self.lang) == "yes":
            self.launch_camera = True
            return self.say("regimen.opening_camera")
        else:
            return self.say("regimen.take_photo")
        try:
            items = [rx_questions.refresh(i) for i in fusion.fuse(voice_items, medicines, self.ctx.drugs)["items"]]
        except Exception as e:
            log.warning("prescription photo fusion failed: %s", type(e).__name__)
            return self.say("ocr.failed")
        if self.claim():
            self._ask_or_readback(items, [])

    def _ask_or_readback(self, items, asked):
        """Ask the next missing piece, or read the list back and ask to save when nothing is left."""
        step = rx_questions.next_question(items, asked)
        if step is None:
            self._readback_lines(items)
            return self.open_pending("confirm_regimen", {"items": items}, ask=[("regimen.confirm_prompt", {})])
        index, field = step
        reply_id, fields = rx_questions.question(items[index], field)
        self.open_pending("rx_missing", {"items": items, "asked": [*asked, rx_questions.key(index, field)],
                                         "cur": [index, field]}, ask=[(reply_id, fields)])
        self.say(reply_id, **fields)

    def _rx_missing(self, payload):
        """Read the answer to the open question, then ask the next gap or read the list back."""
        items, asked = payload["items"], payload["asked"]
        index, field = payload["cur"]
        if not self.text:
            return self._reask(self.pending)
        skipped = rules.is_skip(self.text, self.lang) or (
            rules.yes_no(self.text, self.lang) == "no" and rules.bare_answer(self.text, self.lang))
        new = items if skipped else self._apply_answer(items, index, field)
        if new is None:
            # A question or request is held; an answer with nothing usable leaves the field missing.
            if self._off_topic():
                return self._hold(self.pending)
            new = items
        if self.claim():
            self._ask_or_readback(new, asked)

    def _apply_answer(self, items, index, field):
        """The items with the answer applied: the agent model first when keyed, then rules; None if nothing."""
        if self.ctx.settings.openrouter_api_key:
            asked = rx_questions.english(items[index], field)
            revised = dictation_ai.revise(self.ctx.settings, items, self.text, self.ctx.drugs,
                                          client=self.ctx.llm_client, asked=asked)
            filled = rx_questions.fill_gaps(items, [rx_questions.refresh(i) for i in revised or []])
            if filled:
                return filled
        found = rx_questions.apply_rules(items, index, field, self.text, self.lang, self.ctx.drugs)
        return rx_questions.fill_gaps(items, found) if found else None

    def _read(self, kind):
        reader = self.ctx.reader or ocr.get_reader(self.ctx.settings, client=self.ctx.ocr_client)
        self.ocr_used = self.ctx.settings.ocr_provider
        try:
            return ocr.read_image(kind, self.inputs["image"], self.inputs.get("mime") or "image/jpeg", reader)
        except ocr.OcrFailed:
            self.say("ocr.failed")
            return None

    def _readback_lines(self, items):
        for item in items:
            self.say("regimen.readback", item=item)
            flags = item.get("flags") or []
            if item.get("conflicts"):
                self.say("regimen.conflict", item=item)
            if "photo_only" in flags:
                self.say("regimen.photo_only", item=item)
            gaps = []
            if not schedule.is_schedulable(item) and not item.get("conflicts"):
                gaps = rx_questions.blocking(item)
                if gaps:
                    self.say("regimen.still_missing", item=item, missing=gaps)
                else:
                    self.say("regimen.ask_doctor", item=item)
            said_days = any(c["field"] == "duration_days" for c in item.get("conflicts") or [])
            if "duration_missing" in flags and not said_days and not gaps:
                self.say("rx.duration_not_said", item=item)
        self.say("regimen.confirm_prompt")

    def _save_regimen(self, payload):
        entries = [{"item": item, "schedulable": schedule.is_schedulable(item),
                    "source": (item.get("provenance") or {}).get("item", "voice")}
                   for item in payload["items"]]
        saved = self.store.save_medicines(self.pid, entries, self.today, now=self.now)
        self.say("regimen.saved")
        ids = [m["id"] for m in saved if stock_rules.is_countable(m["item"])]
        for med in saved:
            if med["id"] not in ids:
                self.say("stock.not_counted", item=med["item"])
        if ids:
            self._open_stock_entry(ids)

    # ------------------------------------------------------------ pack flow

    def _photo_pack(self, payload):
        if not self.inputs.get("image"):
            return self.say("stock.take_pack_photo")
        pack = self._read("pack")
        if pack is None:
            return
        found = self._match_pack(pack)
        if found is None:
            return self.say("stock.no_match")
        if not stock_rules.is_countable(found["item"]):
            if self.claim():
                self.say("stock.not_counted", item=found["item"])
            return
        if not self.claim():
            return
        data = {"medicine_id": found["id"], "expiry": pack.get("expiry")}
        count = pack.get("units_per_pack")
        if count:
            return self._ask_stock(data, float(count))
        self.open_pending("units", data)
        self.say("stock.ask_count")

    def _match_pack(self, pack):
        """The one active medicine this pack belongs to, else None."""
        brand = (pack.get("brand") or "").strip()
        if not brand:
            return None
        probe = new_item(1, brand)
        probe["name_heard"] = probe["name_core"] = brand
        matched = match_item(probe, self.ctx.drugs)["name_matched"]
        hits = []
        for m in self.meds.values():
            if not m["active"]:
                continue
            item = m["item"]
            if matched and matched in (m.get("brand"), item.get("name_matched")):
                hits.append(m)
            elif not matched and brand.lower() in (str(item.get("name_core") or "").lower(),
                                                     str(m.get("brand") or "").lower()):
                hits.append(m)
        seen = (pack.get("strength") or "").strip()
        hits = [m for m in hits if not (seen and m["item"].get("strength")
                                        and not fusion._same_strength(seen, m["item"]["strength"]))]
        return hits[0] if len(hits) == 1 else None

    def _units(self, payload):
        count = rules.parse_number(self.text, self.lang)
        if not count or count <= 0:
            return self.say("stock.ask_count")
        if not self.claim():
            return
        self._ask_stock(payload, count)

    def _ask_stock(self, data, count):
        fields = {"item": self.item(data["medicine_id"]), "count": count, "expiry": data.get("expiry")}
        self.open_pending("confirm_stock", {**data, "count": count}, ask=[("stock.readback", fields)])
        self.say("stock.readback", **fields)

    def _save_stock(self, payload):
        # Counting what is at home sets the stock; an add request or a single pack photo adds to it.
        sets = bool(payload.get("entries")) and not payload.get("add")
        saved = False
        for entry in payload.get("entries") or [payload]:
            mid = entry["medicine_id"]
            if mid in self.meds:
                count = float(entry["count"])
                self.store.stock_change(mid, count - (self.store.stock_get(mid) or 0) if sets else count,
                                        "pack", self.now)
                self.say("stock.saved", item=self.item(mid), count=self.store.stock_get(mid) or 0)
                saved = True
        if not saved:
            return self.say("stock.skipped")
        # Medicines of this step that still have no stock are asked for, so none is left unsaid.
        left = [i for i in self._open_ids(payload) if not self.store.stock_get(i)
                and stock_rules.is_countable(self.meds[i]["item"])]
        if left:
            fields = {"items": [self.item(i) for i in left]}
            self.open_pending("stock_entry", {"medicine_ids": left}, ask=[("stock.ask_rest", fields)])
            self.say("stock.ask_rest", **fields)

    # ------------------------------------------------------------ stock step

    def _open_stock_entry(self, ids, add=False):
        ask = "stock.ask_add" if add else "stock.ask_home"
        self.open_pending("stock_entry", {"medicine_ids": ids, **({"add": True} if add else {})}, ask=[(ask, {})])
        self.say(ask)

    def _adding(self):
        """True while the stock step was opened to add to the stock rather than count what is at home."""
        return bool(((self.pending or {}).get("payload") or {}).get("add"))

    def _ask_home_again(self, payload):
        """A no to the stock read-back: ask what they have again instead of dropping it."""
        ids = payload.get("medicine_ids") or [e["medicine_id"] for e in payload.get("entries") or [payload]]
        self._open_stock_entry(ids, add=bool(payload.get("add")))

    def _images(self):
        """The (bytes, mime) photos of this turn."""
        if self.inputs.get("images"):
            return list(self.inputs["images"])
        if self.inputs.get("image"):
            return [(self.inputs["image"], self.inputs.get("mime") or "image/jpeg")]
        return []

    def _open_ids(self, payload):
        return [i for i in payload.get("medicine_ids") or [] if i in self.meds and self.meds[i]["active"]]

    @staticmethod
    def _stock_add(found, mid, units=0.0, strips=0.0, per_strip=None, expiry=None):
        e = found.setdefault(mid, {"medicine_id": mid, "units": 0.0, "strips": 0.0, "per_strip": None,
                                   "expiry": None})
        e["units"] += units
        e["strips"] += strips
        e["per_strip"] = e["per_strip"] or per_strip
        e["expiry"] = e["expiry"] or expiry

    def _stock_entry(self, payload):
        ids = self._open_ids(payload)
        images = self._images()
        if not ids or (self.text and not images and rules.is_skip(self.text, self.lang)):
            if self.claim():
                self.say("stock.skipped")
            return
        if not images and not self.text:
            return self._reask(self.pending)
        if not images and self._is_question():
            return self._hold(self.pending)
        mark = (len(self.lines), len(self.reply_ids))
        found, missed, failed = self._stock_from_photos(ids, images) if images else ({}, 0, False)
        said_skip = False
        if self.text:
            rows = [self.meds[i] for i in ids]
            parsed = stock_ai.read(self.ctx.settings, self.text, rows, client=self.ctx.llm_client)
            parsed = parsed if parsed is not None else stock_ai.fallback(self.text, rows, self.lang)
            said_skip = parsed["skip"]
            for e in parsed["entries"]:
                by_strip = e["unit"] in ("strip", "pack")
                self._stock_add(found, e["medicine_id"], units=0.0 if by_strip else e["count"],
                                strips=e["count"] if by_strip else 0.0, per_strip=e["units_per_strip"])
        if missed:
            self.say("stock.no_match")
        if failed:
            self.say("ocr.failed")
        if not found:
            if images:
                return
            if said_skip:
                if self.claim(mark):
                    self.say("stock.skipped")
                return
            if self._off_topic():
                return self._hold(self.pending)
            self.say("stock.not_caught")
            return self._reask(self.pending)
        if self.claim(mark):
            self._stock_proceed(found, ids)

    def _stock_from_photos(self, ids, images):
        """Count one pack per matched photo. Returns (found, unmatched photos, any reader failure)."""
        reader = self.ctx.reader or ocr.get_reader(self.ctx.settings, client=self.ctx.ocr_client)
        self.ocr_used = self.ctx.settings.ocr_provider
        found, missed, failed = {}, 0, False
        unique = list({hashlib.sha256(data).hexdigest(): (data, mime) for data, mime in images}.values())

        def read_one(photo):
            try:
                return ocr.read_image("pack", photo[0], photo[1] or "image/jpeg", reader)
            except ocr.OcrFailed:
                return None

        with ThreadPoolExecutor(max_workers=max(1, len(unique))) as pool:
            packs = list(pool.map(read_one, unique))
        for pack in packs:
            if pack is None:
                failed = True
                continue
            hit = self._match_pack(pack)
            if hit is None or hit["id"] not in ids:
                missed += 1
                continue
            per = pack.get("units_per_pack")
            self._stock_add(found, hit["id"], strips=1.0, per_strip=float(per) if per else None,
                            expiry=pack.get("expiry"))
        return found, missed, failed

    def _stock_proceed(self, found, ids):
        """Ask the strip size of the next medicine that needs it, else read everything back."""
        entries = list(found.values())
        add = {"add": True} if self._adding() else {}
        for e in entries:
            if e["strips"] and e["per_strip"]:
                e["units"] += e["strips"] * e["per_strip"]
                e["strips"] = 0.0
        need = next((e for e in entries if e["strips"]), None)
        if need:
            fields = {"item": self.item(need["medicine_id"])}
            self.open_pending("stock_units", {"medicine_ids": ids, "entries": entries, **add},
                              ask=[("stock.ask_strip_size", fields)])
            return self.say("stock.ask_strip_size", **fields)
        line = "stock.readback_add_line" if add else "stock.readback_line"
        ask = [(line, {"item": self.item(e["medicine_id"]), "count": e["units"],
                       "expiry": e["expiry"]}) for e in entries]
        ask.append(("stock.confirm_prompt", {}))
        self.open_pending("confirm_stock", {"medicine_ids": ids, "entries": [
            {"medicine_id": e["medicine_id"], "count": e["units"], "expiry": e["expiry"]} for e in entries], **add},
            ask=ask)
        for reply_id, fields in ask:
            self.say(reply_id, **fields)

    def _stock_units(self, payload):
        entries, ids = payload["entries"], self._open_ids(payload)
        need = next((e for e in entries if e["strips"]), None)
        if need is not None and self.text and rules.is_skip(self.text, self.lang):
            entries.remove(need)
        elif need is not None:
            if not self._images() and self._is_question():
                return self._hold(self.pending)
            size = rules.parse_number(self.text, self.lang)
            if not size or not 0 < size <= stock_ai.MAX_STRIP:
                if self._off_topic():
                    return self._hold(self.pending)
                return self._reask(self.pending)
            need["per_strip"] = size
        if not self.claim():
            return
        if not entries:
            return self.say("stock.skipped")
        self._stock_proceed({e["medicine_id"]: e for e in entries}, ids)


_NOTHING = {"not_understood", "dose.nothing_pending"}


def _args_of(action):
    """Handler arguments from a checked action; empty values are left out."""
    tool, ids = action["tool"], action["medicine_ids"]
    if tool == "log_dose":
        args = {"taken": action["taken"], "slot": action["slot"], "medicine_ids": ids}
    elif tool == "stop_medicine":
        args = {"medicine_id": ids[0] if ids else None}
    elif tool == "set_slot_time":
        args = {"slot": action["slot"], "time": action["time"]}
    elif tool == "set_medicine_time":
        args = {"medicine_ids": ids, "slot": action["slot"], "time": action["time"]}
    elif tool == "notify_guardian":
        args = {"kind": action["kind"]}
    elif tool == "day_schedule":
        args = {"slot": action["slot"]}
    else:
        args = {}
    return {k: v for k, v in args.items() if v not in (None, [])}


_OPENS_PENDING = ("stop_medicine", "start_prescription", "start_add_stock", "set_slot_time",
                  "set_medicine_time")

_HANDLERS = {
    "what_now": "_what_now", "day_schedule": "_day_schedule", "log_dose": "_log_dose",
    "start_prescription": "_start_prescription", "start_add_stock": "_start_add_stock",
    "stock_status": "_stock_status", "adherence_summary": "_adherence_summary",
    "notify_guardian": "_notify_guardian", "set_slot_time": "_set_slot_time",
    "set_medicine_time": "_set_medicine_time",
    "stop_medicine": "_stop_medicine", "help": "_say_only", "not_understood": "_say_only",
    "not_allowed": "_say_only", "ask_again": "_say_again",
}
