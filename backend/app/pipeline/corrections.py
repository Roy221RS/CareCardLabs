"""Self-correction detection for Hinglish/Kanglish speech (plan section 6.7).

Returns plain dicts with the keys ``field_guess``, ``previous``, ``final`` and
``span``. DECISION: ``schemas.py`` has no ``Correction`` model, and Member B's
WebSocket bridge and tests both consume dicts, so dicts are the contract.
"""

from __future__ import annotations

import re
from typing import Any

_PREV = r"(?P<prev>[A-Za-z0-9]+(?:\s+[A-Za-z0-9]+)?)"
_FINAL = r"(?P<final>[A-Za-z0-9]+(?:\s+[A-Za-z0-9]+)?)"

# "twice... no, thrice" / "twice, no, thrice" / ", sorry," / "nahi" / "alla"
_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(rf"{_PREV}\s*(?:\.\.\.|…)\s*no\b\s*,?\s*{_FINAL}", re.IGNORECASE),
    re.compile(rf"{_PREV}\s*,\s*no\s*,\s*{_FINAL}", re.IGNORECASE),
    re.compile(rf"{_PREV}\s*,?\s*sorry\b\s*,?\s*{_FINAL}", re.IGNORECASE),
    re.compile(
        rf"{_PREV}\s*(?:\.\.\.|…|,)?\s*(?:nahi|alla)\b\s*,?\s*{_FINAL}",
        re.IGNORECASE,
    ),
    re.compile(rf"make\s+that\s+{_FINAL}", re.IGNORECASE),
)

_FINAL_STOP = {
    "for", "with", "and", "aur", "se", "ko", "hai", "inda", "ge",
    "toh", "to", "then",
}
_PREV_DROP = {
    "one", "two", "three", "tablet", "tablets", "capsule", "capsules",
    "syrup", "dose", "of", "a", "an",
}
_PREV_REJECT = {"doctor", "patient", "haan", "accha", "matlab"}


def _trim_final(raw: str) -> str:
    tokens: list[str] = []
    for token in re.findall(r"[A-Za-z0-9]+", raw):
        if token.lower() in _FINAL_STOP:
            break
        tokens.append(token)
        if len(tokens) == 2:
            break
    return " ".join(tokens)


def _trim_previous(raw: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9]+", raw)
    while tokens and tokens[0].lower() in _PREV_DROP:
        tokens.pop(0)
    if tokens and tokens[0].lower() in _PREV_REJECT:
        return ""
    return " ".join(tokens[-2:])


def _field_guess(previous: str, final: str) -> str:
    text = f"{previous} {final}".lower()
    if any(word in text for word in ("once", "twice", "thrice", "daily", "times", "weekly")):
        return "frequency"
    if any(word in text for word in ("food", "stomach", "empty", "before", "after")):
        return "timing"
    if any(char.isdigit() for char in final) or "tablet" in text or "capsule" in text:
        return "medicine"
    return "value"


def detect_corrections(text: str) -> list[dict[str, Any]]:
    """Find self-corrections and keep the later (final) value."""
    found: list[tuple[int, int, dict[str, Any]]] = []
    for pattern in _PATTERNS:
        for match in pattern.finditer(text or ""):
            final = _trim_final(match.group("final"))
            previous = (
                _trim_previous(match.group("prev"))
                if "prev" in match.groupdict()
                else ""
            )
            if not final or (previous and final.lower() == previous.lower()):
                continue
            found.append(
                (
                    match.start(),
                    match.end(),
                    {
                        "field_guess": _field_guess(previous, final),
                        "previous": previous,
                        "final": final,
                        "span": match.group(0).strip(),
                    },
                )
            )

    found.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    result: list[dict[str, Any]] = []
    last_end = -1
    for start, end, item in found:
        if start < last_end:
            continue
        result.append(item)
        last_end = end
    return result
