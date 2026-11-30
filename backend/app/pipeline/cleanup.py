"""Filler removal for code-mixed consultation transcripts (plan section 6.7).

Only ``clean_text`` is called by Member B (via ``pipeline/segment_processing.py``).
The original ``raw_text`` is never modified — B stores both separately.
"""

from __future__ import annotations

import re

# Standalone fillers only. Kept configurable so the demo can be tuned quickly.
FILLERS: tuple[str, ...] = (
    "um",
    "umm",
    "uh",
    "uhh",
    "hmm",
    "matlab",
    "haan haan",
    "accha",
    "like",
    "you know",
    "aa",
    "ennu",
)

# DECISION: language is accepted for contract compatibility and future
# language-specific lists; the Hindi/Kannada/English fillers above are shared
# across all consultations because the scripts are code-mixed.
_SINGLE = r"um+|uh+|hmm+|matlab|accha|like|aa|ennu"
_PHRASE = r"haan\s+haan|you\s+know"
_FILLER_RE = re.compile(rf"(?<!\w)(?:{_PHRASE}|{_SINGLE})(?!\w)", re.IGNORECASE)
# Safe ASR artifact normalization only. Never touch medicines, doses, vitals,
# durations or other clinical values — if a token is unclear it stays as heard.
_NORMALIZATIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bDoc\b", re.IGNORECASE), "doctor"),
    (re.compile(r"\bdhanyawad\b|\bdhanyavad\b", re.IGNORECASE), "dhanyavaad"),
)
_EMPTY_COMMA_RE = re.compile(r",\s*,")
_LEADING_COMMA_RE = re.compile(r"^\s*,\s*")
_TRAILING_COMMA_RE = re.compile(r",\s*$")
_SPACES_RE = re.compile(r"\s+")


def clean_text(raw: str, language: str = "mixed") -> str:
    """Return the display text with standalone fillers removed."""
    text = raw or ""
    for pattern, replacement in _NORMALIZATIONS:
        text = pattern.sub(replacement, text)
    text = _FILLER_RE.sub("", text)
    # Removing a filler between two commas can leave ", ," behind.
    while True:
        collapsed = _EMPTY_COMMA_RE.sub(",", text)
        if collapsed == text:
            break
        text = collapsed
    text = _LEADING_COMMA_RE.sub("", text)
    text = _TRAILING_COMMA_RE.sub("", text)
    # "ide, ennu." -> "ide, ." would otherwise leave an orphan comma.
    text = re.sub(r",\s*(?=[.!?])", "", text)
    text = re.sub(r"\s*,\s*", ", ", text)
    return _SPACES_RE.sub(" ", text).strip()
