"""Low-confidence cited segment check (block)."""

from __future__ import annotations

from typing import Any

from app.config import settings
from app.safety._helpers import flag
from app.schemas import Patient, SafetyFlagCreate, Segment, SoapNote


def check(
    note: SoapNote,
    patient: Patient,
    segments: list[Segment],
    drugs: list[dict[str, Any]],
) -> list[SafetyFlagCreate]:
    by_id = {segment.id: segment for segment in segments if segment.id is not None}
    flags: list[SafetyFlagCreate] = []
    items = [*note.plan.medicines, *note.objective.vitals]
    for item in items:
        for segment_id in item.source_segment_ids:
            segment = by_id.get(segment_id)
            if (
                segment is not None
                and segment.confidence < settings.confidence_threshold
                and not segment.doctor_fixed
            ):
                flags.append(
                    flag(
                        "low_confidence",
                        "block",
                        f"{item.brand if hasattr(item, 'brand') else item.name} "
                        f"cites unclear segment {segment_id}",
                        item.id,
                    )
                )
                break
    return flags
