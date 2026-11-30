"""Language detection helpers for Phase 10 generate gating.

The plan (section 6.7) says: use the STT-provided language, and when the
consultation is mixed/uncertain the doctor must pick the care-card language.
This module keeps that decision deterministic and backend-side; no LLM is
asked to guess a language.
"""

from __future__ import annotations

from typing import Iterable

KNOWN = {"hi", "kn", "en"}
UNCERTAIN = {"", "mixed", "unknown", "auto", "null", "none"}


def is_specific(language: str | None) -> bool:
    return bool(language) and language.strip().lower() in KNOWN


def update_detected_language(
    current: str | None, observed: Iterable[str | None]
) -> str | None:
    """Keep an explicit STT language; only upgrade an uncertain one."""
    if is_specific(current):
        return current
    for value in observed:
        if is_specific(value):
            return str(value).strip().lower()
    return current or "mixed"


def is_uncertain(
    detected_language: str | None, segment_languages: Iterable[str | None]
) -> bool:
    """True when no single language can be inferred from the transcript."""
    if not is_specific(detected_language):
        return True
    observed = {
        str(value).strip().lower()
        for value in segment_languages
        if value and str(value).strip().lower() not in UNCERTAIN
    }
    # One extra *known* language means the consultation itself is code-mixed;
    # the doctor still has to choose which language the card should use.
    return len(observed - {str(detected_language).strip().lower()}) > 0
