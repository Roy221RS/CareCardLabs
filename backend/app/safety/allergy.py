"""Allergy conflict check (block)."""

from __future__ import annotations

from typing import Any

from app.safety._helpers import drug_for, flag
from app.schemas import Patient, SafetyFlagCreate, Segment, SoapNote


def check(
    note: SoapNote,
    patient: Patient,
    segments: list[Segment],
    drugs: list[dict[str, Any]],
) -> list[SafetyFlagCreate]:
    allergies = {item.lower() for item in patient.allergies if item}
    if not allergies:
        return []

    flags: list[SafetyFlagCreate] = []
    for medicine in note.plan.medicines:
        drug = drug_for(medicine, drugs)
        if drug is None:
            continue
        targets = {str(drug.get("class", "")).lower()}
        targets.update(salt.lower() for salt in drug.get("salts", []))
        if medicine.generic:
            targets.add(medicine.generic.lower())
        matched = allergies & targets
        if matched:
            flags.append(
                flag(
                    "allergy",
                    "block",
                    f"{medicine.brand} conflicts with allergy to "
                    + ", ".join(sorted(matched)),
                    medicine.id,
                )
            )
    return flags
