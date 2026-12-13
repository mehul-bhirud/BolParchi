"""Every tests/scenarios/*.json file is one case: a scripted conversation played through the real app."""
import json

import pytest

from tests.scenario_support import SCENARIO_DIR, Scenario

FILES = sorted(p for p in SCENARIO_DIR.glob("*.json") if p.name != "facts.json")


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_scenario(path, tmp_path):
    Scenario(json.loads(path.read_text(encoding="utf-8")), tmp_path).run()
