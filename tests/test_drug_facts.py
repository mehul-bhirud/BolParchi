"""Drug facts loader and data checks."""
import copy
import json
import re

import pytest

from app.agent import facts
from app.agent.facts import FACTS_PATH
from app.matching import match_item

LANGS = ("en", "hi", "mr", "bn")


def coverage_problems(table, generics):
    """Every generic needs all six fields with text in every language."""
    problems = []
    for g in generics:
        entry = table["generics"].get(g)
        if not entry:
            problems.append(f"{g}: missing")
            continue
        for name in table["fields"]:
            fact = entry["facts"].get(name)
            if fact is None:
                problems.append(f"{g}.{name}: missing")
                continue
            shown = facts._resolve(table, fact)
            for lang in LANGS:
                if not (shown.get(lang) or "").strip():
                    problems.append(f"{g}.{name}.{lang}: empty")
    return problems


def small_table():
    def f(fid, en, hi=""):
        return {"id": fid, "en": en, "hi": hi, "mr": "", "bn": ""}
    para = {name: f(f"paracetamol.{name}", "Text.", "हिंदी") for name in
            ["uses", "how_to_take", "missed_dose", "side_effects", "urgent_warnings", "avoid"]}
    combo = {name: f(f"combo.{name}", "Combo.") for name in para}
    combo["missed_dose"] = {"id": "combo.missed_dose", "same_as": "paracetamol.missed_dose"}
    return {"version": 1, "fields": list(para), "generics": {
        "Paracetamol": {"slug": "paracetamol", "parts": ["Paracetamol"], "facts": para},
        "Combo": {"slug": "combo", "parts": ["Paracetamol"], "facts": combo}}}


@pytest.fixture
def tiny(tmp_path):
    path = tmp_path / "facts.json"
    path.write_text(json.dumps(small_table(), ensure_ascii=False), encoding="utf-8")
    facts.clear_cache()
    yield path
    facts.clear_cache()


@pytest.fixture(scope="module")
def real_table():
    facts.clear_cache()
    return facts.load()


def test_every_generic_has_all_facts_in_all_languages(real_table, seed_drugs):
    generics = sorted({d["generic"] for d in seed_drugs if d["generic"]})
    assert coverage_problems(real_table, generics) == []


def test_missing_translation_fails_the_check():
    table = small_table()
    assert coverage_problems(table, ["Paracetamol"]) != []
    for fact in table["generics"]["Paracetamol"]["facts"].values():
        fact.update(mr="m", bn="b")
    assert coverage_problems(table, ["Paracetamol"]) == []
    table["generics"]["Paracetamol"]["facts"]["uses"]["hi"] = ""
    assert coverage_problems(table, ["Paracetamol"]) == ["Paracetamol.uses.hi: empty"]


def test_unknown_id_is_none(tiny):
    assert facts.text("nope.uses", "en", path=tiny) is None


def test_untranslated_language_is_none_never_english(tiny):
    assert facts.text("paracetamol.uses", "hi", path=tiny) == "हिंदी"
    assert facts.text("paracetamol.uses", "mr", path=tiny) is None


def test_reference_resolves_to_target_text(tiny):
    assert facts.text("combo.missed_dose", "hi", path=tiny) == "हिंदी"
    assert facts.text("combo.missed_dose", "en", path=tiny) == "Text."
    listed = {f["id"]: f for f in facts.facts_for("Combo", path=tiny)}
    assert [f["id"] for f in facts.facts_for("Combo", path=tiny)][2] == "combo.missed_dose"
    assert listed["combo.missed_dose"]["en"] == "Text."


def test_ids_for_dedups_keeps_order_skips_unknown(tiny):
    ids = facts.ids_for(["Combo", "Nothing", "Combo"], path=tiny)
    assert len(ids) == 6 and ids[0] == "combo.uses"
    assert facts.facts_for("Nothing", path=tiny) == []


def test_no_fact_holds_a_digit_in_any_language(real_table):
    bad = [(f["id"], lang) for e in real_table["generics"].values() for f in e["facts"].values()
           for lang in ("en", "hi", "mr", "bn") if re.search(r"\d", f.get(lang, ""))]
    assert bad == []


def test_generic_of_maps_a_patient_row_to_its_generic(seed_drugs):
    table = {"generics": {"Pantoprazole": {}}}
    item = {"name_heard": "Pan", "name_core": "Pan", "amount": None, "unit": None,
            "form": None, "flags": []}
    row = {"brand": "Pan", "generic": None, "item": item}
    facts._cache["x"] = table
    try:
        assert facts.generic_of(row, seed_drugs, path="x") == "Pantoprazole"
        assert facts.generic_of({**row, "generic": "Pantoprazole"}, [], path="x") == "Pantoprazole"
        assert facts.generic_of({"brand": "Zzzzq", "generic": None, "item": {"name_core": "Zzzzq"}},
                                seed_drugs, path="x") is None
    finally:
        facts.clear_cache()
