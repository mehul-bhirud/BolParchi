"""Storage tests. Run against SQLite always, and against Postgres when TEST_DATABASE_URL is set."""

import os
import re

import pytest

from app.store import open_store

PG_URL = os.environ.get("TEST_DATABASE_URL")
BACKENDS = ["sqlite"] + (["postgres"] if PG_URL else [])


@pytest.fixture(params=BACKENDS)
def store(request, tmp_path):
    if request.param == "sqlite":
        return open_store(data_dir=tmp_path, database_url="")
    s = open_store(data_dir=tmp_path, database_url=PG_URL)
    s.reset_for_tests()
    return s


def make(store, **overrides):
    args = dict(language="hi", source="clinician", private=False, handoff="link",
                source_text="Pan 40 ek goli", items=[{"n": 1, "name_heard": "पैन 40"}],
                reader_mode="rules", edits=2, seconds_to_confirm=9)
    args.update(overrides)
    return store.create_card(**args)


def test_create_and_read_back(store):
    card = make(store)
    assert len(card["id"]) == 22 and re.fullmatch(r"\d{6}", card["short_code"])
    again = store.get_card(card["id"])
    assert again["items"] == [{"n": 1, "name_heard": "पैन 40"}]
    assert again["private"] is False and again["source"] == "clinician"
    assert again["created_at"][:4].isdigit()


def test_play_only_has_no_short_code(store):
    assert make(store, handoff="play_only")["short_code"] is None


def test_private_flag_round_trips(store):
    assert store.get_card(make(store, private=True)["id"])["private"] is True


def test_unknown_card(store):
    assert store.get_card("nope") is None
    assert store.find_by_short_code("000000") is None


def test_find_by_short_code(store):
    card = make(store)
    assert store.find_by_short_code(card["short_code"]) == card["id"]


def test_events(store):
    card = make(store)
    store.add_event(card["id"], "check", 1, False)
    store.add_event(card["id"], "play_all", None, None)
    events = store.events(card["id"])
    assert [e["kind"] for e in events] == ["check", "play_all"]
    assert events[0]["correct"] == 0 and events[1]["correct"] is None
