"""Small shared helpers for the pure safety checks."""

from __future__ import annotations

import re
from typing import Any

from app.schemas import SafetyFlagCreate

_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
}


def flag(
    kind: str, severity: str, message: str, item_id: str | None
) -> SafetyFlagCreate:
    return SafetyFlagCreate(
        type=kind, severity=severity, message=message, related_item_id=item_id
    )


def drug_for(medicine: Any, drugs: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((d for d in drugs if d["brand"] == medicine.brand), None)


def first_number(text: str | None) -> float | None:
    if not text:
        return None
    match = re.search(r"\d+(?:\.\d+)?", text)
    if match:
        return float(match.group())
    for word, value in _NUMBER_WORDS.items():
        if re.search(rf"\b{word}\b", text.lower()):
            return float(value)
    return None


def count_per_dose(dose_text: str | None) -> float:
    value = first_number(dose_text)
    return value if value is not None else 1.0


def doses_per_day(frequency: str | None) -> float:
    if not frequency:
        return 1.0
    lowered = frequency.lower()
    for word, value in (
        ("thrice", 3), ("twice", 2), ("once", 1),
        ("four times", 4), ("three times", 3), ("two times", 2),
    ):
        if word in lowered:
            return float(value)
    value = first_number(lowered)
    return value if value is not None else 1.0


def strength_per_dose_mg(medicine: Any, drug: dict[str, Any]) -> float | None:
    """Convert the prescribed strength + dose into mg per single administration."""
    dose = count_per_dose(medicine.dose)
    if "strength_mg_per_5ml" in drug:
        ml_match = re.search(r"(\d+(?:\.\d+)?)\s*ml", (medicine.dose or "").lower())
        ml = float(ml_match.group(1)) if ml_match else 5.0
        return float(drug["strength_mg_per_5ml"]) * ml / 5.0
    mg = first_number(medicine.strength)
    if mg is None:
        mg = drug.get("strength_mg")
    if mg is None:
        return None
    return float(mg) * dose
