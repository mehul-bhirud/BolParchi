"""Shared test helpers. Item shape follows docs/architecture/module-interfaces.md section 1."""
import copy
import pathlib

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def make_item(**overrides):
    """Return a full default medicine item dict, with overrides applied.

    `slots` may be given as a partial dict or an iterable of slot names; missing
    slots default to False.
    """
    item = {
        "n": 1,
        "name_heard": "",
        "name_core": "",
        "name_matched": None,
        "generic": None,
        "match_status": None,
        "match_options": [],
        "strength": None,
        "form": None,
        "amount": None,
        "unit": None,
        "unit_source": None,
        "slots": {"morning": False, "afternoon": False, "evening": False, "night": False},
        "bedtime": False,
        "food": None,
        "duration_days": None,
        "continue": False,
        "as_needed": False,
        "as_needed_reason": None,
        "max_per_day": None,
        "special": False,
        "source_text": "",
        "flags": [],
        "not_said": [],
    }
    slots = overrides.pop("slots", None)
    if slots is not None:
        if isinstance(slots, dict):
            item["slots"].update(slots)
        else:
            for name in slots:
                item["slots"][name] = True
    item.update(copy.deepcopy(overrides))
    return item


@pytest.fixture(scope="session")
def repo_root():
    return REPO_ROOT


@pytest.fixture(scope="session")
def drugs_csv(repo_root):
    return repo_root / "app" / "data" / "drugs.csv"


@pytest.fixture(scope="session")
def seed_drugs(drugs_csv):
    from app.matching import load_drugs

    return load_drugs(drugs_csv)
