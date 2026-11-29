"""Duplicate active ingredient check (block)."""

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
    active: dict[str, set[str]] = {}
    for brand in patient.active_medicines:
        drug = next((d for d in drugs if d["brand"] == brand), None)
        if drug is not None:
            active[brand] = {salt.lower() for salt in drug["salts"]}

    prescribed: list[tuple[str, str, set[str]]] = []
    for medicine in note.plan.medicines:
        drug = drug_for(medicine, drugs)
        if drug is not None:
            salts = {salt.lower() for salt in drug["salts"]}
        elif medicine.generic:
            salts = {medicine.generic.lower()}
        else:
            salts = set()
        prescribed.append((medicine.id, medicine.brand, salts))

    flags: list[SafetyFlagCreate] = []
    for index, (item_id, brand, salts) in enumerate(prescribed):
        if not salts:
            continue
        for active_brand, active_salts in active.items():
            overlap = salts & active_salts
            if overlap:
                flags.append(
                    flag(
                        "duplicate_salt",
                        "block",
                        f"{brand} duplicates active medicine {active_brand} "
                        f"({', '.join(sorted(overlap))})",
                        item_id,
                    )
                )
        for _, other_brand, other_salts in prescribed[:index]:
            overlap = salts & other_salts
            if overlap:
                flags.append(
                    flag(
                        "duplicate_salt",
                        "block",
                        f"{brand} duplicates {other_brand} "
                        f"({', '.join(sorted(overlap))})",
                        item_id,
                    )
                )
    return flags
