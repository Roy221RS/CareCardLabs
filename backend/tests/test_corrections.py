"""Member C — Phase 2: self-correction detection (≥5 cases)."""

from __future__ import annotations

import pytest

from app.pipeline.corrections import detect_corrections


def test_english_ellipsis_correction() -> None:
    result = detect_corrections(
        "Dolo 650, one tablet twice... no, thrice daily for three days."
    )
    assert len(result) == 1
    assert result[0]["final"] == "thrice daily"
    assert "twice" in result[0]["previous"]
    assert result[0]["field_guess"] == "frequency"
    assert "no, thrice" in result[0]["span"]


def test_comma_no_correction() -> None:
    result = detect_corrections("one tablet, no, two tablets")
    assert result
    assert result[0]["final"] == "two tablets"


def test_sorry_correction_switches_medicine() -> None:
    result = detect_corrections("Dolo 650, sorry, Calpol 250")
    assert result[0]["final"] == "Calpol 250"
    assert result[0]["field_guess"] == "medicine"


def test_hindi_nahi_correction() -> None:
    result = detect_corrections("after food nahi before food")
    assert result[0]["previous"] == "after food"
    assert result[0]["final"] == "before food"
    assert result[0]["field_guess"] == "timing"


def test_kannada_alla_correction() -> None:
    result = detect_corrections("moru dina alla eradu dina")
    assert result[0]["final"] == "eradu dina"


def test_make_that_correction() -> None:
    result = detect_corrections("Make that Azithral 500")
    assert result[0]["final"] == "Azithral 500"
    assert result[0]["previous"] == ""


def test_no_correction_returns_empty_list() -> None:
    assert detect_corrections("Fever for three days, one tablet after food") == []
