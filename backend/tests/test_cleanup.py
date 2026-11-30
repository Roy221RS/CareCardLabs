"""Member C — Phase 2: filler removal (≥5 cases, including Indic patterns)."""

from __future__ import annotations

import pytest

from app.pipeline.cleanup import clean_text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("umm mujhe teen din se fever hai", "mujhe teen din se fever hai"),
        ("Doctor, umm, mujhe fever hai", "Doctor, mujhe fever hai"),
        ("haan haan accha, thik hai", "thik hai"),
        ("you know, matlab, body pain bhi hai", "body pain bhi hai"),
        ("Kal raat 101 tha, hmm", "Kal raat 101 tha"),
        (
            "Magu ge eradu dina inda jwara ide, ennu.",
            "Magu ge eradu dina inda jwara ide.",
        ),
        ("Dolo 650, one tablet twice daily", "Dolo 650, one tablet twice daily"),
    ],
)
def test_clean_text_removes_only_fillers(raw: str, expected: str) -> None:
    assert clean_text(raw, "mixed") == expected


def test_clean_text_normalizes_safe_asr_artifacts() -> None:
    assert clean_text("Hello, Doc.", "en") == "Hello, doctor."
    assert clean_text("Okay, dhanyawad.", "mixed") == "Okay, dhanyavaad."


def test_clean_text_preserves_raw_input() -> None:
    raw = "umm Dolo 650"
    assert raw == "umm Dolo 650"
    assert clean_text(raw, "en") == "Dolo 650"


def test_language_argument_is_accepted_for_all_supported_codes() -> None:
    for language in ("hi", "kn", "en", "mixed"):
        assert clean_text("uh, fever", language) == "fever"
