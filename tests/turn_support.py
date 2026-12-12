"""Helpers for the turn tests: a movable clock, a seeded patient and a one call turn runner."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.agent.turn import TurnContext, handle_turn
from app.config import Settings
from app.matching import load_drugs
from app.store import open_store
from tests.conftest import REPO_ROOT, make_item

IST = ZoneInfo("Asia/Kolkata")
DAY = datetime(2026, 12, 5, 8, 0, tzinfo=IST)


class MovableClock:
    def __init__(self, now):
        self.current = now

    def now(self):
        return self.current

    def at(self, hour, minute=0, days=0):
        self.current = (DAY + timedelta(days=days)).replace(hour=hour, minute=minute)


def make_settings(tmp_path, **kw):
    return Settings(data_dir=tmp_path, public_base_url="", clinic_name="", **kw)


def pill(name="Pan", slots=("morning",), unit="tablet", amount=1, duration_days=5, **kw):
    return make_item(name_heard=name, name_core=name, name_matched=name, amount=amount, unit=unit,
                     slots=list(slots), duration_days=duration_days, **kw)


class Rig:
    """A store, a patient with a patient device and a guardian device, and a turn runner."""

    def __init__(self, tmp_path, **settings):
        self.store = open_store(data_dir=tmp_path, database_url="")
        self.clock = MovableClock(DAY)
        self.settings = make_settings(tmp_path, **settings)
        self.drugs = load_drugs(REPO_ROOT / "app" / "data" / "drugs.csv")
        self.patient = self.store.create_patient("en", "Asia/Kolkata", None)
        self.devices = {
            "patient": self.store.create_device("patient", "en", self.patient["id"], "h-patient"),
            "guardian": self.store.create_device("guardian", "en", self.patient["id"], "h-guardian"),
        }
        self.ctx = TurnContext(store=self.store, settings=self.settings, clock=self.clock,
                               drugs=self.drugs)

    @property
    def pid(self):
        return self.patient["id"]

    def seed(self, item=None, stock=10, schedulable=True):
        med = self.store.save_medicines(
            self.pid, [{"item": item or pill(), "schedulable": schedulable, "source": "voice"}],
            DAY.date())[0]
        if stock:
            self.store.stock_change(med["id"], stock, "seed", DAY)
        return med

    def turn(self, text=None, role="patient", event="press", **inputs):
        patient = self.store.get_patient(self.pid)
        payload = {"transcript": text, "event": event, **inputs}
        return handle_turn(self.ctx, self.devices[role], patient, payload)

    def ids(self, result):
        return result["debug"]["reply_ids"]

    def statuses(self):
        return [d["status"] for d in self.store.list_doses(self.pid, DAY.date() - timedelta(days=1),
                                                          DAY.date() + timedelta(days=1))]
