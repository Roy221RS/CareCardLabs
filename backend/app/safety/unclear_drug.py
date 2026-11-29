"""Unclear drug name check (block)."""

from __future__ import annotations

from typing import Any

from app.pipeline.drug_matcher import match_drug
from app.safety._helpers import flag
from app.schemas import Patient, SafetyFlagCreate, Segment, SoapNote


def check(
    note: SoapNote,
    patient: Patient,
    segments: list[Segment],
    drugs: list[dict[str, Any]],
) -> list[SafetyFlagCreate]:
    flags: list[SafetyFlagCreate] = []
    for medicine in note.plan.medicines:
        match = match_drug(medicine.brand)
        if match is None:
            message = f"{medicine.brand} did not match the drug dictionary"
        elif len(match["candidates"]) > 1:
            message = (
                f"{medicine.brand} matched multiple candidates: "
                + ", ".join(match["candidates"])
            )
        else:
            continue
        flags.append(flag("unclear_drug", "block", message, medicine.id))
    return flags
