"""Chat line filter: drops any line that could carry a fact."""
import pytest

from app.agent.chatfilter import accept, names_for
from tests.conftest import make_item

REGIMEN = [make_item(name_heard="Pan 40", name_core="Pan", name_matched="Pan", generic="Pantoprazole"),
           make_item(name_heard="Dolo 650", name_core="Dolo", name_matched="Dolo", generic="Paracetamol")]


@pytest.fixture(scope="module")
def names(seed_drugs):
    return names_for(REGIMEN, seed_drugs)


def test_plain_encouragement_is_kept(names):
    assert accept("  Good job, keep it up  ", names, "en") == "Good job, keep it up"


@pytest.mark.parametrize("line", [
    "Take 2 tablets", "तीन बजे", "৩টায়", "३ गोली",
    "teen goli lena",
    "Take Paan now", "Take Paracetamol", "paracetamols", "Dolo is good",
    "Do you feel fine?",
    "पैन लीजिए", "अब क्रोसिन लीजिए",
    "दोन गोळ्या घ्या", "তিনটি খান", "দুটো খান",
])
def test_fact_carrying_lines_are_dropped(names, line):
    assert accept(line, names, "en") is None


def test_length_limit(names):
    assert accept("a" * 120, names, "en") == "a" * 120
    assert accept("a" * 121, names, "en") is None
    assert accept("   ", names, "en") is None
