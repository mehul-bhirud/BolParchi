"""Conversation memory: window, age, isolation, follow-up flag and the turn write."""
from datetime import timedelta

from app.agent import memory, rules
from tests.test_store_v2 import NOW, store  # noqa: F401  (store is a fixture)
from tests.turn_support import Rig


def _patient(store):
    return store.create_patient("en", "Asia/Kolkata", None)["id"]


def test_recent_returns_last_six_oldest_first(store):
    pid = _patient(store)
    for n in range(7):
        memory.remember(store, pid, "dev", "patient", f"q{n}", f"a{n}", "x", NOW + timedelta(minutes=n))
    got = store.memory_recent(pid, "dev", NOW + timedelta(minutes=7))
    assert [t["transcript"] for t in got] == [f"q{n}" for n in range(1, 7)]
    assert got[0]["reply"] == "a1" and got[0]["role"] == "patient"


def test_exchange_past_thirty_minutes_is_dropped(store):
    pid = _patient(store)
    memory.remember(store, pid, "dev", "patient", "old", "reply", None, NOW)
    assert store.memory_recent(pid, "dev", NOW + timedelta(minutes=31)) == []
    assert store.memory_recent(pid, "dev", NOW) == []


def test_write_deletes_old_rows_without_a_read(store):
    pid = _patient(store)
    memory.remember(store, pid, "dev", "patient", "old", "reply", None, NOW)
    memory.remember(store, pid, "dev", "patient", "new", "reply", None, NOW + timedelta(minutes=31))
    rows = store._run("SELECT transcript FROM conversation_turns", (), "all")
    assert [r["transcript"] for r in rows] == ["new"]


def test_other_device_or_patient_sees_nothing(store):
    pid, other = _patient(store), _patient(store)
    memory.remember(store, pid, "dev", "patient", "hi", "hello", None, NOW)
    assert store.memory_recent(pid, "dev2", NOW) == []
    assert store.memory_recent(other, "dev", NOW) == []


def test_follow_up_with_empty_memory_needs_context(store):
    pid = _patient(store)
    sig = rules.signals("and the evening one?", "en", "patient", [])
    assert memory.recall(store, pid, "dev", NOW, sig)["needs_context"] is True
    memory.remember(store, pid, "dev", "patient", "which medicine now", "Pan", None, NOW)
    assert memory.recall(store, pid, "dev", NOW, sig)["needs_context"] is False


def test_real_turn_writes_one_memory_row(tmp_path):
    rig = Rig(tmp_path)
    rig.seed()
    result = rig.turn("what now")
    rows = rig.store.memory_recent(rig.pid, rig.devices["patient"]["id"], rig.clock.now())
    spoken = " ".join(line["text"] for line in result["lines"])
    assert len(rows) == 1 and rows[0]["transcript"] == "what now" and rows[0]["reply"] == spoken
