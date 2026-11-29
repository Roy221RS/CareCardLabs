"""Paediatric mg/kg dose check (block)."""

from __future__ import annotations

from typing import Any

from app.safety._helpers import drug_for, flag, strength_per_dose_mg
from app.schemas import Patient, SafetyFlagCreate, Segment, SoapNote


def check(
    note: SoapNote,
    patient: Patient,
    segments: list[Segment],
    drugs: list[dict[str, Any]],
) -> list[SafetyFlagCreate]:
    # Unknown age/weight is "Not stated", not adult or paediatric. Never
    # invent a dose range from missing patient data.
    if (
        patient.age_years is None
        or patient.weight_kg is None
        or patient.age_years >= 12
        or patient.weight_kg <= 0
    ):
        return []

    flags: list[SafetyFlagCreate] = []
    for medicine in note.plan.medicines:
        drug = drug_for(medicine, drugs)
        if drug is None or "paediatric_mg_per_kg_per_dose" not in drug:
            continue
        mg = strength_per_dose_mg(medicine, drug)
        if mg is None:
            continue
        per_kg = mg / patient.weight_kg
        low, high = drug["paediatric_mg_per_kg_per_dose"]
        if per_kg < low or per_kg > high:
            flags.append(
                flag(
                    "paediatric_dose",
                    "block",
                    f"{medicine.brand} is {per_kg:.1f} mg/kg per dose "
                    f"(demo range {low}-{high})",
                    medicine.id,
                )
            )
    return flags
