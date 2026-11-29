"""Indian brand-name drug dictionary matching (plan .md section 6.7).

Demo reference values only — the UI must label them as not for clinical use.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz

_DRUGS_PATH = Path(__file__).resolve().parents[2] / "data" / "drugs.json"
_FUZZY_THRESHOLD = 85

_ONES = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
}
_TENS = {
    "ten": 10, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_SPECIAL = {"hundred": 100, "thousand": 1000}
_NUMBER_WORDS = {**_ONES, **_TENS, **_SPECIAL}


def _number_words_to_digits(tokens: list[str]) -> list[str]:
    out: list[str] = []
    i = 0
    while i < len(tokens):
        word = tokens[i]
        next_word = tokens[i + 1] if i + 1 < len(tokens) else None
        # "six fifty" -> 650, "twenty five" -> 25, "five hundred" -> 500.
        if word in _ONES and next_word in _TENS and next_word != "ten":
            out.append(str(_ONES[word] * 100 + _TENS[next_word]))
            i += 2
            continue
        if word in _ONES and next_word == "hundred":
            out.append(str(_ONES[word] * 100))
            i += 2
            continue
        if word in _TENS and next_word in _ONES:
            out.append(str(_TENS[word] + _ONES[next_word]))
            i += 2
            continue
        if word in _NUMBER_WORDS:
            out.append(str(_NUMBER_WORDS[word]))
            i += 1
            continue
        out.append(word)
        i += 1
    return out


def normalize(text: str) -> str:
    """Lowercase, drop punctuation, collapse spaces, convert number words."""
    stripped = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    tokens = _number_words_to_digits(stripped.split())
    return re.sub(r"\s+", " ", " ".join(tokens)).strip()


@lru_cache(maxsize=1)
def get_drugs() -> tuple[dict[str, Any], ...]:
    with _DRUGS_PATH.open(encoding="utf-8") as handle:
        return tuple(json.load(handle))


@lru_cache(maxsize=1)
def _alias_index() -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for drug in get_drugs():
        for alias in [drug["brand"], *drug["aliases"]]:
            index[normalize(alias)] = drug
    return index


def _strength(drug: dict[str, Any]) -> str | None:
    if "strength_mg" in drug:
        return f"{drug['strength_mg']} mg"
    if "strength_mg_per_5ml" in drug:
        return f"{drug['strength_mg_per_5ml']} mg/5ml"
    return None


def _result(
    drug: dict[str, Any], score: float, candidates: list[str]
) -> dict[str, Any]:
    return {
        "brand": drug["brand"],
        "generic_salts": list(drug["salts"]),
        "strength": _strength(drug),
        "score": round(score, 1),
        "candidates": candidates,
    }


def get_drug_by_brand(brand: str) -> dict[str, Any] | None:
    """Exact brand lookup for the safety engine."""
    return next((drug for drug in get_drugs() if drug["brand"] == brand), None)


def match_drug(name: str) -> dict[str, Any] | None:
    """Return the best dictionary match, or None when nothing clears the threshold.

    Multiple candidate brands are returned in ``candidates`` so the safety
    engine can raise ``unclear_drug`` when the match is ambiguous.
    """
    normalized = normalize(name)
    if not normalized:
        return None

    exact = _alias_index().get(normalized)
    if exact is not None:
        return _result(exact, 100.0, [exact["brand"]])

    scored: list[tuple[float, dict[str, Any]]] = []
    for drug in get_drugs():
        best = max(
            fuzz.ratio(normalized, normalize(alias))
            for alias in [drug["brand"], *drug["aliases"]]
        )
        if best >= _FUZZY_THRESHOLD:
            scored.append((best, drug))
    if not scored:
        return None

    scored.sort(key=lambda item: item[0], reverse=True)
    candidates: list[str] = []
    for _, drug in scored:
        if drug["brand"] not in candidates:
            candidates.append(drug["brand"])
    return _result(scored[0][1], scored[0][0], candidates)
