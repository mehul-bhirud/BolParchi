"""Name matching tests: M1-M6 (docs/03 section 7), 06 section 2.2, rule 9 and unit_missing."""
import copy

import pytest

from app.matching import load_drugs, match_item
from tests.conftest import make_item


def drug(brand, generic, form="tablet", strengths=(), aliases=(), spoken_hi="", spoken_bn=""):
    return {
        "brand": brand, "strengths": list(strengths), "generic": generic, "form": form,
        "aliases": list(aliases), "spoken_hi": spoken_hi, "spoken_bn": spoken_bn,
    }


def heard(core, strength=None, **kw):
    full = f"{core} {strength}" if strength else core
    return make_item(name_heard=full, name_core=core, strength=strength, **kw)


# ---- load_drugs ----

def test_load_drugs_returns_dicts_with_contract_keys(seed_drugs):
    assert len(seed_drugs) >= 30
    for d in seed_drugs:
        assert set(d) >= {"brand", "strengths", "generic", "form", "aliases", "spoken_hi", "spoken_bn"}
        assert isinstance(d["strengths"], list)
        assert isinstance(d["aliases"], list)


def test_load_drugs_parses_pipe_lists(seed_drugs):
    by_brand = {d["brand"]: d for d in seed_drugs}
    assert by_brand["Crocin"]["strengths"] == ["500", "650"]
    assert by_brand["Pan"]["aliases"] == ["Pen", "Paan"]
    assert by_brand["Pan"]["generic"] == "Pantoprazole"
    assert by_brand["Pan"]["spoken_hi"] == "पैन"
    assert by_brand["Digene"]["strengths"] == []


# ---- M1-M4 against the seed list ----

# SPEC-QUESTION: M1 says "matched, Pan 40, Pantoprazole"; 09 section 3 says name_matched is the
# brand ("Pan"), and M2 says "Pan". Tests expect the brand "Pan".
@pytest.mark.parametrize(
    "fid,core,strength,brand,generic",
    [
        ("M1", "Pan", "40", "Pan", "Pantoprazole"),
        ("M2", "Pen", "40", "Pan", "Pantoprazole"),
        ("M3", "Azi", "500", "Azee", "Azithromycin"),
    ],
)
def test_matched_against_seed(seed_drugs, fid, core, strength, brand, generic):
    out = match_item(heard(core, strength), seed_drugs)
    assert out["match_status"] == "matched"
    assert out["name_matched"] == brand
    assert out["generic"] == generic
    assert not {"name_ambiguous", "name_unmatched"} & set(out["flags"])


def test_m4_unmatched_xyzolam(seed_drugs):
    out = match_item(heard("Xyzolam", "3"), seed_drugs)
    assert out["match_status"] == "unmatched"
    assert "name_unmatched" in out["flags"]
    assert out["name_matched"] is None
    assert out["generic"] is None


def test_m5_ambiguous_two_close_entries():
    drugs = [drug("Alphax", "GenericX"), drug("Alphay", "GenericY")]
    out = match_item(heard("Alpha"), drugs)
    assert out["match_status"] == "ambiguous"
    assert set(out["match_options"]) == {"Alphax", "Alphay"}
    assert "name_ambiguous" in out["flags"]


def test_m6_same_brand_name_twice_is_ambiguous_by_rule_7():
    drugs = [drug("Linamac", "Linagliptin"), drug("Linamac", "Linezolid")]
    out = match_item(heard("Linamac"), drugs)
    assert out["match_status"] == "ambiguous"
    assert "name_ambiguous" in out["flags"]
    assert out["match_options"].count("Linamac") >= 1


# ---- 06 section 2.2 ----

# SPEC-QUESTION: whether a heard "pan40" (strength fused to the name) is split before scoring is not
# specified; name_core here is the bare name with varying case/spacing/hyphens, strength separate.
@pytest.mark.parametrize(
    "heard_text,core",
    [("pan40", "pan"), ("PAN 40", "PAN"), ("Pan-40", "Pan"), ("pan 40", "pan"), ("P a n", "P a n")],
)
def test_exact_brand_match_is_case_and_space_insensitive(seed_drugs, heard_text, core):
    item = make_item(name_heard=heard_text, name_core=core, strength="40")
    out = match_item(item, seed_drugs)
    assert out["match_status"] == "matched"
    assert out["name_matched"] == "Pan"


def test_devanagari_alias_matches(seed_drugs):
    item = make_item(name_heard="पैन 40", name_core="पैन", strength="40")
    out = match_item(item, seed_drugs)
    assert out["match_status"] == "matched"
    assert out["name_matched"] == "Pan"
    assert out["generic"] == "Pantoprazole"


@pytest.mark.parametrize("core", ["", "a", "x", "pa"])
def test_empty_or_very_short_name_is_unmatched(seed_drugs, core):
    out = match_item(make_item(name_heard=core, name_core=core), seed_drugs)
    assert out["match_status"] == "unmatched"
    assert "name_unmatched" in out["flags"]


def test_unknown_strength_keeps_match_and_adds_nothing(seed_drugs):
    out = match_item(heard("Pan", "100"), seed_drugs)
    assert out["match_status"] == "matched"
    assert out["name_matched"] == "Pan"
    assert out["strength"] == "100"
    assert set(out["flags"]) == set()


def test_match_item_does_not_mutate_input(seed_drugs):
    item = heard("Pan", "40", amount=1.0)
    before = copy.deepcopy(item)
    out = match_item(item, seed_drugs)
    assert item == before
    assert out is not item


def test_nothing_else_is_filled_from_list(seed_drugs):
    item = heard("Telma", "40", amount=1.0)
    out = match_item(item, seed_drugs)
    assert out["strength"] == "40"
    assert out["duration_days"] is None
    assert out["food"] is None
    assert not any(out["slots"].values())


# ---- Rule 9: unit and form fill; unit_missing ----

def test_rule9_tablet_unit_filled_from_list(seed_drugs):
    out = match_item(heard("Telma", "40", amount=1.0), seed_drugs)
    assert out["match_status"] == "matched"
    assert out["unit"] == "tablet"
    assert out["unit_source"] == "list"
    assert out["form"] == "tablet"
    assert "unit_missing" not in out["flags"]


def test_rule9_capsule_unit_filled_from_list(seed_drugs):
    out = match_item(heard("Omez", "20", amount=1.0), seed_drugs)
    assert out["unit"] == "capsule"
    assert out["unit_source"] == "list"
    assert out["form"] == "capsule"
    assert "unit_missing" not in out["flags"]


def test_rule9_syrup_does_not_fill_ml_without_spoken_unit(seed_drugs):
    out = match_item(heard("Digene", amount=10.0), seed_drugs)
    assert out["match_status"] == "matched"
    assert out["unit"] is None
    assert "unit_missing" in out["flags"]


def test_rule9_said_unit_is_kept(seed_drugs):
    item = heard("Ascoril", amount=10.0, unit="ml", unit_source="said", form="syrup")
    out = match_item(item, seed_drugs)
    assert out["unit"] == "ml"
    assert out["unit_source"] == "said"
    assert "unit_missing" not in out["flags"]


def test_rule9_existing_form_is_not_overwritten(seed_drugs):
    out = match_item(heard("Telma", "40", amount=1.0, form="capsule"), seed_drugs)
    assert out["form"] == "capsule"


def test_rule9_no_amount_means_no_unit_fill_and_no_unit_missing(seed_drugs):
    out = match_item(heard("Telma", "40"), seed_drugs)
    assert out["unit"] is None
    assert out["unit_source"] is None
    assert "unit_missing" not in out["flags"]


def test_rule9_not_applied_when_unmatched():
    out = match_item(heard("Xyzolam", amount=1.0), [drug("Pan", "Pantoprazole")])
    assert out["match_status"] == "unmatched"
    assert out["unit"] is None
    assert out["unit_source"] is None
    assert out["form"] is None
    assert "unit_missing" in out["flags"]


def test_rule9_not_applied_when_ambiguous():
    drugs = [drug("Alphax", "GenericX"), drug("Alphay", "GenericY")]
    out = match_item(heard("Alpha", amount=1.0), drugs)
    assert out["match_status"] == "ambiguous"
    assert out["unit"] is None
    assert "unit_missing" in out["flags"]


def test_unit_missing_not_raised_when_amount_unset():
    out = match_item(heard("Xyzolam"), [drug("Pan", "Pantoprazole")])
    assert "unit_missing" not in out["flags"]
    assert "name_unmatched" in out["flags"]


def test_unit_missing_added_without_dropping_existing_flags(seed_drugs):
    item = heard("Xyzolam", amount=1.0, flags=["timing_missing"])
    out = match_item(item, seed_drugs)
    assert set(out["flags"]) == {"timing_missing", "unit_missing", "name_unmatched"}


# ---- generic names ----

def test_generic_name_matches_the_single_brand(seed_drugs):
    out = match_item(heard("Losartan", "50"), seed_drugs)
    assert out["match_status"] == "matched" and out["name_matched"] == "Losar"


def test_generic_shared_by_brands_is_ambiguous_and_lists_them(seed_drugs):
    out = match_item(heard("paracetamol", "500"), seed_drugs)
    assert out["match_status"] == "ambiguous"
    assert {"Crocin", "Dolo", "Calpol"} <= set(out["match_options"])


def test_brand_still_matches_and_unrelated_word_does_not(seed_drugs):
    assert match_item(heard("Pan", "40"), seed_drugs)["name_matched"] == "Pan"
    assert match_item(heard("zzqxv"), seed_drugs)["match_status"] == "unmatched"


def test_one_part_of_a_combination_is_never_a_match(seed_drugs):
    for word in ("Domperidone", "Levocetirizine", "Montelukast", "Clavulanic Acid"):
        out = match_item(heard(word), seed_drugs)
        assert out["match_status"] != "matched" and out["name_matched"] is None, word


def test_paracetamol_options_exclude_combinations(seed_drugs):
    out = match_item(heard("paracetamol", "500"), seed_drugs)
    assert "Combiflam" not in out["match_options"]
