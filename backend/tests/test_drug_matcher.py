import pytest

from app.pipeline.drug_matcher import match_drug, normalize


@pytest.mark.parametrize(
    ("spoken", "expected_brand"),
    [
        ("dolo six fifty", "Dolo 650"),
        ("augmenten", "Augmentin 625"),
        ("pan dee", "Pan-D"),
        ("Dolo 650", "Dolo 650"),
        ("calpol syrup", "Calpol 250 Suspension"),
    ],
)
def test_known_drugs_match(spoken: str, expected_brand: str) -> None:
    match = match_drug(spoken)
    assert match is not None
    assert match["brand"] == expected_brand


def test_unknown_word_does_not_match() -> None:
    assert match_drug("xylophonic") is None


def test_normalisation_converts_number_words_and_punctuation() -> None:
    assert normalize("Dolo, six fifty!") == "dolo 650"
    assert normalize("Azithral five hundred") == "azithral 500"


def test_match_carries_salts_and_strength() -> None:
    match = match_drug("dolo six fifty")
    assert match is not None
    assert match["generic_salts"] == ["paracetamol"]
    assert match["strength"] == "650 mg"
