import pytest

from app.ocr.fusion import fuse
from app.pipeline import read_text


def voice(text, drugs):
    return read_text(text, drugs)["items"]


def photo(name="Pan", **fields):
    med = {"name": name, "strength": None, "amount": None, "unit": None, "slots": [],
           "food": None, "duration_days": None, "notes": None}
    med.update(fields)
    return med


def only(result):
    assert len(result["items"]) == 1
    return result["items"][0]


def test_strength_conflict_is_left_empty_and_flagged_never_resolved(seed_drugs):
    items = voice("Pan 40 ek goli subah 5 din", seed_drugs)
    out = only(fuse(items, [photo(strength="20 mg")], seed_drugs))
    assert out["strength"] is None
    assert out["conflicts"] == [{"field": "strength", "voice": "40", "photo": "20 mg"}]
    assert "conflict" in out["flags"]


def test_agreeing_fields_are_kept_with_provenance_both(seed_drugs):
    items = voice("Pan 40 ek goli subah 5 din", seed_drugs)
    out = only(fuse(items, [photo(strength="40 mg", amount=1, unit="tablet", slots=["morning"],
                                  duration_days=5)], seed_drugs))
    assert out["conflicts"] == []
    assert out["strength"] == "40"
    assert out["amount"] == 1 and out["unit"] == "tablet" and out["slots"]["morning"]
    assert out["duration_days"] == 5
    for field in ("strength", "amount", "slots", "duration_days"):
        assert out["provenance"][field] == "both"
    assert out["flags"] == []


def test_field_only_in_photo_is_kept_with_photo_provenance(seed_drugs):
    items = voice("Pan 40 ek goli subah 5 din", seed_drugs)
    out = only(fuse(items, [photo(food="after")], seed_drugs))
    assert out["food"] == "after"
    assert out["provenance"]["food"] == "photo"
    assert out["provenance"]["strength"] == "voice"


def test_photo_fills_a_gap_and_clears_its_flag(seed_drugs):
    items = voice("Paan 40 mg one tablet morning", seed_drugs)
    assert "duration_missing" in items[0]["flags"]
    out = only(fuse(items, [photo(duration_days=7)], seed_drugs))
    assert out["duration_days"] == 7
    assert "duration_missing" not in out["flags"]


def test_conflicting_times_leave_slots_empty_and_raise_timing_missing(seed_drugs):
    items = voice("Pan 40 ek goli subah 5 din", seed_drugs)
    out = only(fuse(items, [photo(slots=["night"])], seed_drugs))
    assert not any(out["slots"].values())
    assert out["conflicts"][0]["field"] == "slots"
    assert {"timing_missing", "conflict"} <= set(out["flags"])


def test_third_photo_medicine_is_included_as_photo_only(seed_drugs):
    items = voice("Pan 40 ek goli subah 5 din", seed_drugs)
    result = fuse(items, [photo(strength="40 mg"), photo("Dolo", strength="650 mg", amount=1,
                                                         slots=["night"], duration_days=3)],
                  seed_drugs)
    assert [i["name_matched"] for i in result["items"]] == ["Pan", "Dolo"]
    extra = result["items"][1]
    assert extra["provenance"]["item"] == "photo"
    assert "photo_only" in extra["flags"]
    assert "photo_only" in result["flags"]


def test_misspelt_name_pairs_through_matching(seed_drugs):
    items = voice("Paan 40 mg one tablet morning", seed_drugs)
    result = fuse(items, [photo("Pan", strength="40 mg")], seed_drugs)
    assert len(result["items"]) == 1
    assert result["items"][0]["provenance"]["item"] == "both"


def test_skipped_photo_passes_items_through_as_voice(seed_drugs):
    items = voice("Pan 40 subah. Dolo 650 night", seed_drugs)
    result = fuse(items, None, seed_drugs)
    assert [i["name_matched"] for i in result["items"]] == ["Pan", "Dolo"]
    assert all(i["provenance"]["item"] == "voice" and i["conflicts"] == [] for i in result["items"])
    assert result["items"][0]["flags"] == items[0]["flags"]
    assert result["flags"] == []


def test_two_voice_lines_of_one_brand_pair_with_photo_lines_in_order(seed_drugs):
    items = voice("Pan 40 subah. Pan 40 raat.", seed_drugs)
    lines = [photo(slots=["morning"], duration_days=5), photo(slots=["night"], duration_days=10)]
    first, second = fuse(items, lines, seed_drugs)["items"]
    assert first["slots"]["morning"] and first["duration_days"] == 5
    assert second["slots"]["night"] and second["duration_days"] == 10
    assert first["conflicts"] == [] and second["conflicts"] == []


def test_voice_ongoing_against_photo_days_is_a_conflict(seed_drugs):
    items = voice("Pan 40 ek goli subah continue", seed_drugs)
    assert items[0]["continue"]
    out = only(fuse(items, [photo(duration_days=5)], seed_drugs))
    assert out["conflicts"][0]["field"] == "duration_days"
    assert out["duration_days"] is None


def test_unit_conflict_stays_empty_after_the_drug_list_fill(seed_drugs):
    from app.agent.replies import dose_lines
    items = voice("Pan 40 ek goli subah 5 din", seed_drugs)
    out = only(fuse(items, [photo(unit="capsule")], seed_drugs))
    assert out["unit"] is None
    assert "unit_missing" in out["flags"] and "conflict" in out["flags"]
    assert "tablet" not in " ".join(dose_lines(out, "en")).lower()


@pytest.mark.parametrize("raw", ["Tablets", "Tablet", "tab", "TABS", "Tab."])
def test_photo_unit_is_normalised_and_never_a_false_conflict(seed_drugs, raw):
    items = voice("Pan 40 ek goli subah 5 din", seed_drugs)
    out = only(fuse(items, [photo(strength="40 mg", amount=1, unit=raw, slots=["morning"],
                                  duration_days=5)], seed_drugs))
    assert out["unit"] == "tablet"
    assert out["conflicts"] == []
    assert "conflict" not in out["flags"]


def test_photo_only_unit_variants_become_canonical(seed_drugs):
    out = only(fuse([], [photo("Crocin", amount=1, unit="Caps", slots=["morning"], duration_days=3)],
                    seed_drugs))
    assert out["unit"] == "capsule"
    assert "unit_missing" not in out["flags"]


def test_unknown_photo_unit_is_dropped_and_blocks_scheduling(seed_drugs):
    from app.domain.schedule import BLOCKING_FLAGS
    out = only(fuse([], [photo("Crocin", amount=1, unit="sachet", slots=["morning"], duration_days=3)],
                    seed_drugs))
    assert out["unit"] is None and out["form"] is None
    assert "unit_missing" in out["flags"] and "unit_missing" in BLOCKING_FLAGS


def test_blank_or_null_photo_name_is_dropped(seed_drugs):
    meds = [photo("   ", amount=1, unit="tablet"), photo(None, amount=1, unit="tablet"),
            photo("Pan", amount=1, unit="tablet", slots=["morning"], duration_days=3)]
    out = fuse([], meds, seed_drugs)
    assert [i["name_heard"] for i in out["items"]] == ["Pan"]
    assert [i["n"] for i in out["items"]] == [1]


def test_schemas_allow_only_known_units_and_a_null_name():
    from app.ocr.schemas import PRESCRIPTION_SCHEMA, errors
    base = photo("Pan", unit="tablet")
    assert errors(PRESCRIPTION_SCHEMA, {"medicines": [base]}) == []
    assert errors(PRESCRIPTION_SCHEMA, {"medicines": [dict(base, unit=None, name=None)]}) == []
    assert errors(PRESCRIPTION_SCHEMA, {"medicines": [dict(base, unit="Tablets")]}) != []
