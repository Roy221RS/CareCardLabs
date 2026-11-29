"""Source-span verification (plan .md section 6.6: unsourced check)."""

from __future__ import annotations

import re

from app.pipeline.drug_matcher import get_drug_by_brand, normalize
from app.schemas import DOCTOR_MANUAL_SOURCE, SafetyFlagCreate, Segment, SoapNote


def _contains(text: str, needle: str) -> bool:
    return bool(needle) and re.search(
        rf"(?<!\w){re.escape(needle)}(?!\w)", text
    ) is not None


def _medicine_supported(
    brand: str, generic: str | None, segment_ids: list[int], by_id: dict[int, Segment]
) -> bool:
    names = {normalize(brand)}
    if generic:
        names.add(normalize(generic))
    drug = get_drug_by_brand(brand)
    if drug is not None:
        names.update(normalize(alias) for alias in drug["aliases"])
    names.discard("")
    for segment_id in segment_ids:
        segment = by_id.get(segment_id)
        if segment is None:
            continue
        text = normalize(segment.clean_text)
        if any(_contains(text, name) for name in names):
            return True
    return False


def _vital_supported(
    value: str, segment_ids: list[int], by_id: dict[int, Segment]
) -> bool:
    needle = normalize(value)
    for segment_id in segment_ids:
        segment = by_id.get(segment_id)
        if segment is None:
            continue
        if _contains(normalize(segment.clean_text), needle):
            return True
    return False


def verify_sources(note: SoapNote, segments: list[Segment]) -> list[SafetyFlagCreate]:
    """Flag medicines/vitals whose cited segments are missing or unsupported."""
    by_id = {segment.id: segment for segment in segments if segment.id is not None}
    flags: list[SafetyFlagCreate] = []

    for medicine in note.plan.medicines:
        if getattr(medicine, "source", None) == DOCTOR_MANUAL_SOURCE:
            flags.append(
                SafetyFlagCreate(
                    type="doctor_entered",
                    severity="info",
                    message=f"Medicine {medicine.brand} was entered manually by the doctor",
                    related_item_id=medicine.id,
                )
            )
            continue
        missing = [
            sid for sid in medicine.source_segment_ids if sid not in by_id
        ]
        if not medicine.source_segment_ids:
            flags.append(
                SafetyFlagCreate(
                    type="unsourced",
                    severity="block",
                    message=f"Medicine {medicine.brand} has no source segment",
                    related_item_id=medicine.id,
                )
            )
        elif missing:
            flags.append(
                SafetyFlagCreate(
                    type="unsourced",
                    severity="block",
                    message=(
                        f"Medicine {medicine.brand} cites missing segments: "
                        + ", ".join(str(sid) for sid in missing)
                    ),
                    related_item_id=medicine.id,
                )
            )
        elif not _medicine_supported(
            medicine.brand, medicine.generic, medicine.source_segment_ids, by_id
        ):
            flags.append(
                SafetyFlagCreate(
                    type="unsourced",
                    severity="block",
                    message=(
                        f"Cited segments do not mention {medicine.brand}"
                    ),
                    related_item_id=medicine.id,
                )
            )

    for vital in note.objective.vitals:
        if getattr(vital, "source", None) == DOCTOR_MANUAL_SOURCE:
            flags.append(
                SafetyFlagCreate(
                    type="doctor_entered",
                    severity="info",
                    message=f"Vital {vital.name} was entered manually by the doctor",
                    related_item_id=vital.id,
                )
            )
            continue
        missing = [sid for sid in vital.source_segment_ids if sid not in by_id]
        if not vital.source_segment_ids:
            flags.append(
                SafetyFlagCreate(
                    type="unsourced",
                    severity="block",
                    message=f"Vital {vital.name} has no source segment",
                    related_item_id=vital.id,
                )
            )
        elif missing:
            flags.append(
                SafetyFlagCreate(
                    type="unsourced",
                    severity="block",
                    message=(
                        f"Vital {vital.name} cites missing segments: "
                        + ", ".join(str(sid) for sid in missing)
                    ),
                    related_item_id=vital.id,
                )
            )
        elif not _vital_supported(
            vital.value, vital.source_segment_ids, by_id
        ):
            flags.append(
                SafetyFlagCreate(
                    type="unsourced",
                    severity="block",
                    message=f"Cited segments do not mention {vital.value}",
                    related_item_id=vital.id,
                )
            )

    for advice in note.plan.advice:
        if getattr(advice, "source", None) == DOCTOR_MANUAL_SOURCE:
            flags.append(
                SafetyFlagCreate(
                    type="doctor_entered",
                    severity="info",
                    message=f"Advice {advice.id} was entered manually by the doctor",
                    related_item_id=advice.id,
                )
            )
            continue
        missing = [sid for sid in advice.source_segment_ids if sid not in by_id]
        if not advice.source_segment_ids:
            flags.append(
                SafetyFlagCreate(
                    type="unsourced",
                    severity="block",
                    message=f"Advice {advice.id} has no source segment",
                    related_item_id=advice.id,
                )
            )
        elif missing:
            flags.append(
                SafetyFlagCreate(
                    type="unsourced",
                    severity="block",
                    message=(
                        f"Advice {advice.id} cites missing segments: "
                        + ", ".join(str(sid) for sid in missing)
                    ),
                    related_item_id=advice.id,
                )
            )

    return flags
