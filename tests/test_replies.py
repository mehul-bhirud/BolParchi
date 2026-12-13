"""Reply builder: every id in every language, built from fixed patterns only."""
import json
import pathlib
import unicodedata

import pytest

from app.agent import replies
from app.sentences import LANGUAGES, dose_phrase
from tests.conftest import make_item

PAN = make_item(name_heard="Pan 40", amount=1.0, unit="tablet", slots=["morning"], food="after",
                conflicts=[{"field": "strength", "voice": "40", "photo": "20"}])
FIELDS = dict(items=[PAN], item=PAN, slot="morning", count=30, expiry="2027-01",
              entries=[{"item": PAN, "days": 3}, {"item": PAN, "days": None}],
              missing=["amount", "times"], options=["Dolo", "Crocin"], days=3, taken=4, missed=1, not_confirmed=2, time="09:00", period="afternoon", code="123456", words="I feel dizzy")
AGENT_DIR = pathlib.Path(__file__).resolve().parent.parent / "app" / "patterns" / "agent"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_id_builds_in_every_language(lang):
    data = json.loads((AGENT_DIR / f"{lang}.json").read_text(encoding="utf-8"))
    assert set(data["replies"]) == replies.all_ids()
    assert ("review_note" in data) == (lang in ("mr", "bn"))
    for rid in sorted(replies.all_ids()):
        lines = replies.build(rid, lang, **FIELDS)
        assert lines and all(isinstance(x, str) and x.strip() for x in lines), rid


def test_due_line_names_the_brand_and_amount_word():
    lines = replies.build("what_now.due", "en", items=[PAN])
    assert any("Pan 40" in x and "one tablet" in x for x in lines)
    hi = replies.build("what_now.due", "hi", items=[PAN])
    assert any("Pan 40" in x and "एक गोली" in x for x in hi)


def test_conflict_shows_both_values_and_never_picks_one():
    lines = replies.build("regimen.conflict", "en", item=PAN)
    assert any("40" in x and "20" in x for x in lines)


def test_unknown_id_and_missing_field_fail():
    with pytest.raises(ValueError):
        replies.build("no.such.id", "en")
    with pytest.raises(ValueError):
        replies.build("stock.readback", "en", item=PAN)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_answer_lines_carry_no_digit(lang):
    for rid in ("answer.ask_doctor", "answer.offer_family", "answer.which_medicine"):
        assert not any(unicodedata.category(c) == "Nd" for line in replies.build(rid, lang) for c in line)
