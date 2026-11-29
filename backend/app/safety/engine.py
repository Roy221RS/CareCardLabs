"""Safety engine: runs all deterministic checks and persists flags."""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

from app.models import SafetyFlag as SafetyFlagRow
from app.safety import (
    allergy,
    duplicate_salt,
    low_confidence,
    paediatric_dose,
    unclear_drug,
    unsourced,
)
from app.safety._helpers import flag
from app.schemas import (
    CareCard,
    Patient,
    SafetyFlagCreate,
    Segment,
    SoapNote,
)

_CHECKS = (
    allergy.check,
    duplicate_salt.check,
    paediatric_dose.check,
    unclear_drug.check,
    unsourced.check,
    low_confidence.check,
)


def _correction_check(note: SoapNote) -> list[SafetyFlagCreate]:
    flags: list[SafetyFlagCreate] = []
    for medicine in note.plan.medicines:
        if medicine.corrected and not medicine.correction_confirmed:
            flags.append(
                flag(
                    "correction",
                    "warn",
                    f"{medicine.brand} has an unconfirmed correction "
                    f"({medicine.corrected.previous} -> {medicine.corrected.final})",
                    medicine.id,
                )
            )
    return flags


def _care_card_mismatch_check(
    note: SoapNote, care_card: CareCard | None
) -> list[SafetyFlagCreate]:
    if care_card is None:
        return []
    by_id = {item.medicine_id: item for item in care_card.medicine_schedule}
    flags: list[SafetyFlagCreate] = []
    soap_ids = {medicine.id for medicine in note.plan.medicines}
    for medicine in note.plan.medicines:
        card_item = by_id.get(medicine.id)
        if card_item is None:
            flags.append(
                flag(
                    "care_card_mismatch",
                    "block",
                    f"Care card is missing {medicine.brand}",
                    medicine.id,
                )
            )
            continue
        if medicine.duration and card_item.days is not None:
            import re

            match = re.search(r"\d+", medicine.duration)
            soap_days = int(match.group()) if match else None
            if soap_days is not None and soap_days != card_item.days:
                flags.append(
                    flag(
                        "care_card_mismatch",
                        "block",
                        f"Care card days ({card_item.days}) differ from SOAP "
                        f"({soap_days}) for {medicine.brand}",
                        medicine.id,
                    )
                )
    for card_item in care_card.medicine_schedule:
        if card_item.medicine_id not in soap_ids:
            flags.append(
                flag(
                    "care_card_mismatch",
                    "block",
                    f"Care card has {card_item.medicine_id} which is not in SOAP",
                    card_item.medicine_id,
                )
            )
    return flags


def _missing_core_check(note: SoapNote) -> list[SafetyFlagCreate]:
    flags: list[SafetyFlagCreate] = []
    for medicine in note.plan.medicines:
        missing = [
            name
            for name, value in (
                ("dose", medicine.dose),
                ("frequency", medicine.frequency),
                ("duration", medicine.duration),
            )
            if not value
        ]
        if missing:
            flags.append(
                flag(
                    "missing_core",
                    "warn",
                    f"{medicine.brand} is missing {', '.join(missing)}",
                    medicine.id,
                )
            )
    return flags


def run_checks(
    note: SoapNote,
    patient: Patient,
    segments: list[Segment],
    drugs: list[dict[str, Any]],
    care_card: CareCard | None = None,
) -> list[SafetyFlagCreate]:
    flags: list[SafetyFlagCreate] = []
    for check in _CHECKS:
        flags.extend(check(note, patient, segments, drugs))
    flags.extend(_correction_check(note))
    flags.extend(_care_card_mismatch_check(note, care_card))
    flags.extend(_missing_core_check(note))
    return flags


def upsert_flags(
    session: Session,
    consultation_id: int,
    proposed: list[SafetyFlagCreate],
) -> None:
    """Insert new flags, preserve resolutions, drop stale open flags."""
    existing = session.exec(
        select(SafetyFlagRow).where(
            SafetyFlagRow.consultation_id == consultation_id
        )
    ).all()
    by_key = {
        (row.type, row.related_item_id, row.message): row for row in existing
    }
    produced_keys: set[tuple] = set()

    for item in proposed:
        key = (item.type, item.related_item_id, item.message)
        produced_keys.add(key)
        if key not in by_key:
            session.add(
                SafetyFlagRow(
                    consultation_id=consultation_id,
                    type=item.type,
                    severity=item.severity,
                    message=item.message,
                    related_item_id=item.related_item_id,
                    status="open",
                )
            )

    for key, row in by_key.items():
        if key not in produced_keys and row.status == "open":
            session.delete(row)
    session.flush()
