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


@pytest.mark.parametrize("line", [
    "Double the dose tonight", "Once is enough", "Take it twice", "thrice daily is fine", "Take twelve",
    "Triple it", "half is fine", "a dozen is ok", "nineteen", "fifty and sixty", "a hundred", "zero left",
    "ek baar lijiye", "do baar lena", "dugna lena", "aadha lijiye", "दुगना लीजिए", "आधा लीजिए",
    "दोनदा घ्या", "দুবার খান", "একবার", "তিনবার",
])
def test_frequency_multiplier_and_number_words_are_dropped(names, line):
    assert accept(line, names, "en") is None


@pytest.mark.parametrize("line", [
    "Take your dose", "Two doses", "One tablet", "a pill is fine", "the capsule helps",
    "goli lijiye", "गोली लीजिए", "गोळी घ्या", "বড়ি খান", "ট্যাবলেট খান", "Use two puffs", "five drops",
    "a spoon of it", "ml of syrup", "apply it",
])
def test_dose_and_unit_words_are_dropped(names, line):
    assert accept(line, names, "en") is None


@pytest.mark.parametrize("line", [
    "Take it tonight", "In the morning", "Have it in the evening", "at night", "this afternoon",
    "raat ko lijiye", "subah lena", "shaam ko", "dopahar mein", "सुबह लीजिए", "सकाळी घ्या", "রাতে খান",
    "at bedtime", "before lunch",
])
def test_slot_and_time_words_are_dropped(names, line):
    assert accept(line, names, "en") is None
