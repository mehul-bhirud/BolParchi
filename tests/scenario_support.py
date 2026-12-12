"""Scenario runner: plays a JSON script of turns, calls and sweeps through the real app.

A scenario names its patient, devices, seed medicines and scripted STT; each step sets the clock and
states what it expects. Checks on stored state are named facts from tests/scenarios/facts.json.
"""
import json
from datetime import datetime, timedelta

from app import sweeper
from tests.api_support import Api, check_response, wav_bytes
from tests.conftest import REPO_ROOT
from tests.turn_support import IST, pill

SCENARIO_DIR = REPO_ROOT / "tests" / "scenarios"
FACTS = json.loads((SCENARIO_DIR / "facts.json").read_text(encoding="utf-8"))


def dig(value, path):
    """Follow a dotted path through dicts and lists."""
    for part in path.split("."):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def substitute(value, saved):
    if isinstance(value, str) and value.startswith("$"):
        return saved[value[1:]]
    if isinstance(value, dict):
        return {k: substitute(v, saved) for k, v in value.items()}
    return value


class Scenario:
    def __init__(self, spec, tmp_path):
        self.spec, self.saved = spec, {}
        self.start = datetime.fromisoformat(spec["start"]).replace(tzinfo=IST)
        settings = dict(spec.get("settings", {}))
        if spec.get("stt"):
            settings.setdefault("sarvam_api_key", "test-key")
        self.api = Api(tmp_path, **settings)
        self.api.clock.current = self.start
        self.language = spec["patient"]["language"]
        self._devices()
        self._seed()

    # ---------------------------------------------------------------- setup

    @property
    def store(self):
        return self.api.store

    @property
    def pid(self):
        return self.store.list_patients()[0]["id"]

    def _devices(self):
        guardians = []
        for name, d in self.spec["devices"].items():
            self.api.register(name, d["role"], d.get("language", self.language))
            if d["role"] == "guardian":
                guardians.append((name, d))
        patient = next(n for n, d in self.spec["devices"].items() if d["role"] == "patient")
        if self.spec["patient"].get("slot_times"):
            r = self.api.call(patient, "PATCH", "/patient", json={"slot_times": self.spec["patient"]["slot_times"]})
            assert r.status_code == 200, r.text
        for name, d in guardians:
            if d.get("paired", True):
                assert self.api.pair(patient, name).status_code == 200
            if d.get("push_token"):
                self.api.call(name, "PATCH", "/device", json={"push_token": d["push_token"]})

    def _seed(self):
        for entry in self.spec.get("seed", []):
            spec = dict(entry)
            stock = spec.pop("stock", None)
            name = spec.pop("name")
            item = pill(name, slots=tuple(spec.pop("slots")), **spec)
            med = self.store.save_medicines(
                self.pid, [{"item": item, "schedulable": True, "source": "voice"}], self.start.date())[0]
            if stock:
                self.store.stock_change(med["id"], stock, "seed", self.start)

    # ---------------------------------------------------------------- facts

    def medicine(self, name):
        rows = [m for m in self.store.list_medicines(self.pid, active_only=False)
                if name in (m["brand"], m["item"].get("name_heard"))]
        assert rows, f"no medicine called {name}"
        return rows[-1]

    def fact(self, name):
        spec = FACTS[name]
        kind = spec["kind"]
        if kind == "dose_status":
            day = self.start.date() + timedelta(days=spec.get("day", 0))
            med = self.medicine(spec["medicine"])
            rows = [d for d in self.store.list_doses(self.pid, day, day)
                    if d["medicine_id"] == med["id"] and d["slot"] == spec["slot"]]
            return rows[0]["status"] if rows else "none"
        if kind == "dose_count":
            rows = self.store.list_doses(self.pid, self.start.date() - timedelta(days=2),
                                         self.start.date() + timedelta(days=10))
            return sum(1 for d in rows if d["status"] == spec["status"])
        if kind == "stock_units":
            return self.store.stock_get(self.medicine(spec["medicine"])["id"])
        if kind == "medicine_count":
            rows = self.store.list_medicines(self.pid, active_only=False)
            return sum(1 for m in rows if "active" not in spec or m["active"] == spec["active"])
        if kind == "medicine_field":
            return self.medicine(spec["medicine"])[spec["field"]]
        if kind == "alert_count":
            return sum(1 for a in self.store.list_alerts(self.pid) if spec.get("alert") in (None, a["kind"]))
        if kind == "pending_kind":
            pending = self.store.pending_get(self.pid, self.api.clock.now())
            return pending["kind"] if pending else None
        raise AssertionError(f"unknown fact kind {kind}")

    # ---------------------------------------------------------------- steps

    def run(self):
        for number, step in enumerate(self.spec["steps"], start=1):
            label = f"step {number} ({step['do']})"
            self._set_clock(step)
            getattr(self, "_" + step["do"])(step, label)
            for name, expected in (step.get("facts") or {}).items():
                assert self.fact(name) == expected, f"{label}: fact {name} is {self.fact(name)!r}, want {expected!r}"

    def _set_clock(self, step):
        if "at" in step:
            hour, minute = (int(p) for p in step["at"].split(":"))
            day = self.start.date() + timedelta(days=step.get("day", 0))
            self.api.clock.current = datetime(day.year, day.month, day.day, hour, minute, tzinfo=IST)

    def _turn(self, step, label):
        audio = image = None
        if step.get("audio"):
            self.api.stt.transcripts.append(self.spec["stt"][step["audio"]])
            audio = wav_bytes()
        if step.get("image"):
            image = b"FIXTURE:" + step["image"].encode() + b"\n"
        r = self.api.turn(step["device"], step.get("say"), step.get("event", "press"), audio=audio, image=image)
        assert r.status_code == step.get("status", 200), f"{label}: {r.status_code} {r.text}"
        if r.status_code != 200:
            return
        body, want = r.json(), step.get("expect") or {}
        check_response("POST", "/turn", r.status_code, body)
        ids = body["debug"]["reply_ids"]
        if "reply_ids" in want:
            assert ids == want["reply_ids"], f"{label}: reply ids {ids}"
        for rid in want.get("reply_ids_include", []):
            assert rid in ids, f"{label}: {rid} missing from {ids}"
        for rid in want.get("reply_ids_exclude", []):
            assert rid not in ids, f"{label}: {rid} present in {ids}"
        if "action" in want:
            assert body["action"]["type"] == want["action"], f"{label}: action {body['action']}"
        if "camera_kind" in want:
            assert body["action"]["camera_kind"] == want["camera_kind"], f"{label}: {body['action']}"
        for field in ("intent", "stt", "ocr"):
            if field in want:
                assert body["debug"][field] == want[field], f"{label}: debug {body['debug']}"

    def _call(self, step, label):
        body = substitute(step.get("json"), self.saved) if "json" in step else None
        r = self.api.call(step.get("device"), step["method"], step["path"], json=body)
        assert r.status_code == step.get("status", 200), f"{label}: {r.status_code} {r.text}"
        data = r.json() if r.content else {}
        if r.content and r.headers.get("content-type", "").startswith("application/json"):
            check_response(step["method"], step["path"], r.status_code, data)
        for path, expected in (step.get("expect") or {}).items():
            assert dig(data, path) == expected, f"{label}: {path} is {dig(data, path)!r}"
        for var, path in (step.get("save") or {}).items():
            self.saved[var] = dig(data, path)

    def _sweep(self, step, label):
        result = sweeper.run_sweep(self.api.app.state.ctx, self.api.clock.now())
        for key, expected in (step.get("expect") or {}).items():
            assert result[key] == expected, f"{label}: {key} is {result[key]}"
