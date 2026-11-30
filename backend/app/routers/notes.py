"""Generation endpoint: extraction, sourcing, safety flags and persistence."""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import ValidationError
from sqlmodel import Session, select

from app.audit import log_action
from app.db import get_session
from app.models import CareCard as CareCardRow
from app.models import Consultation as ConsultationRow
from app.models import Note as NoteRow
from app.models import Patient as PatientRow
from app.models import SafetyFlag as SafetyFlagRow
from app.models import TranscriptSegment, utcnow
from app.pipeline.drug_matcher import get_drugs
from app.pipeline.extraction_bridge import call_generate_care_card, call_generate_soap
from app.pipeline.language import is_uncertain
from app.pipeline.missing_fields import review_worklist
from app.routers.audio import pregenerate_audio
from app.safety.engine import run_checks, upsert_flags
from app.whatsapp_text import build_message
from app.schemas import (
    DOCTOR_MANUAL_SOURCE,
    AdviceItem,
    CardMedicine,
    CareCard,
    CareCardPatch,
    CareCardResponse,
    Consultation,
    FlagResolveRequest,
    GenerateRequest,
    GenerateResponse,
    ManualEntry,
    ManualEntryResponse,
    Medicine,
    NotePatch,
    NoteResponse,
    Patient,
    ReviewResponse,
    SafetyFlag,
    Segment,
    SoapNote,
    WhatsAppText,
)

router = APIRouter()


@router.post(
    "/consultations/{consultation_id}/generate", response_model=GenerateResponse
)
async def generate(
    consultation_id: int,
    payload: GenerateRequest,
    session: Session = Depends(get_session),
) -> dict:
    consultation = session.get(ConsultationRow, consultation_id)
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found")
    if consultation.status not in {"ended", "generated"}:
        raise HTTPException(
            status_code=409, detail="Consultation must be ended before generation"
        )

    patient_row = session.get(PatientRow, consultation.patient_id)
    if patient_row is None:
        raise HTTPException(status_code=404, detail="Patient not found")

    all_segments = session.exec(
        select(TranscriptSegment)
        .where(TranscriptSegment.consultation_id == consultation_id)
        .order_by(TranscriptSegment.seq)
    ).all()
    usable_rows = [s for s in all_segments if not s.flagged or s.doctor_fixed]
    if not usable_rows:
        raise HTTPException(status_code=409, detail="No usable transcript segments")

    patient = Patient.model_validate(patient_row)
    segments = [Segment.model_validate(row) for row in usable_rows]

    uncertain_language = is_uncertain(
        consultation.detected_language, [segment.language for segment in segments]
    )
    # DECISION: mixed/uncertain speech never auto-picks a card language. The
    # request schema already requires the doctor's choice; keep this guard so
    # direct/internal callers cannot bypass it.
    if uncertain_language and not payload.care_card_language:
        raise HTTPException(
            status_code=409,
            detail="Care card language is required for mixed or uncertain speech",
        )

    try:
        note: SoapNote = await call_generate_soap(segments, patient)
        care_card: CareCard = await call_generate_care_card(
            note, patient, payload.care_card_language
        )
    except ModuleNotFoundError as exc:
        raise HTTPException(status_code=503, detail="Extraction provider unavailable") from exc
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    all_pydantic_segments = [Segment.model_validate(row) for row in all_segments]
    flag_data = run_checks(
        note, patient, all_pydantic_segments, list(get_drugs()), care_card
    )

    note_row = session.exec(
        select(NoteRow).where(NoteRow.consultation_id == consultation_id)
    ).first()
    if note_row is None:
        note_row = NoteRow(
            consultation_id=consultation_id,
            soap_json=note.model_dump(mode="json"),
            status="draft",
            version=1,
            updated_at=utcnow(),
        )
        session.add(note_row)
    else:
        note_row.soap_json = note.model_dump(mode="json")
        note_row.version += 1
        note_row.updated_at = utcnow()
        session.add(note_row)

    card_row = session.exec(
        select(CareCardRow).where(CareCardRow.consultation_id == consultation_id)
    ).first()
    if card_row is None:
        card_row = CareCardRow(
            consultation_id=consultation_id,
            language=payload.care_card_language,
            content_json=care_card.model_dump(mode="json"),
            status="draft",
            version=1,
        )
        session.add(card_row)
    else:
        card_row.language = payload.care_card_language
        card_row.content_json = care_card.model_dump(mode="json")
        card_row.version += 1
        session.add(card_row)

    session.flush()

    upsert_flags(session, consultation_id, flag_data)

    consultation.status = "generated"
    consultation.care_card_language = payload.care_card_language
    session.add(consultation)
    log_action(
        session,
        consultation_id,
        "language_selected",
        after={
            "detected": consultation.detected_language,
            "selected": payload.care_card_language,
            "uncertain": uncertain_language,
        },
    )
    session.commit()

    flags = session.exec(
        select(SafetyFlagRow)
        .where(SafetyFlagRow.consultation_id == consultation_id)
        .order_by(SafetyFlagRow.id)
    ).all()
    return {
        "note_id": note_row.id,
        "care_card_id": card_row.id,
        "note": note.model_dump(mode="json"),
        "care_card": care_card.model_dump(mode="json"),
        "flags": [SafetyFlag.model_validate(f).model_dump(mode="json") for f in flags],
    }


def _container_for_path(data: dict[str, Any], field_path: str) -> tuple[Any, str]:
    parts = field_path.split(".")
    node: Any = data
    for part in parts[:-1]:
        if isinstance(node, list):
            node = next(
                (
                    item
                    for item in node
                    if isinstance(item, dict) and (
                        item.get("id") == part or item.get("medicine_id") == part
                    )
                ),
                None,
            )
        elif isinstance(node, dict):
            node = node.get(part)
        else:
            node = None
        if node is None:
            raise HTTPException(status_code=422, detail="Invalid field_path")
    return node, parts[-1]


def _apply_patch(data: dict[str, Any], field_path: str | None, value: Any, remove: bool) -> dict[str, Any]:
    if field_path is None:
        return data
    container, key = _container_for_path(data, field_path)
    if (
        isinstance(container, dict)
        and isinstance(container.get(key), list)
        and (remove or value is not None)
    ):
        # Path ends at a list (e.g. "plan.medicines"): edit an item by id.
        container = container[key]
    if isinstance(container, list):
        # For list edits, `value` identifies the item (its id or a full object).
        item_id = key
        if isinstance(value, str):
            item_id = value
        elif isinstance(value, dict) and ("id" in value or "medicine_id" in value):
            item_id = value.get("id") or value.get("medicine_id")
        if remove:
            container[:] = [
                item
                for item in container
                if not (isinstance(item, dict) and (item.get("id") or item.get("medicine_id")) == item_id)
            ]
        elif isinstance(value, list):
            # Doctor-pasted JSON lists add several items to a list field at once.
            container.extend(value)
        elif isinstance(value, dict):
            target = next(
                (
                    item
                    for item in container
                    if isinstance(item, dict) and (item.get("id") or item.get("medicine_id")) == item_id
                ),
                None,
            )
            if target is not None:
                target.update(value)
            else:
                container.append(value)
        else:
            # Scalar values (e.g. a doctor-typed diet line) are appended.
            container.append(value)
    elif isinstance(container, dict):
        if remove:
            container.pop(key, None)
        else:
            container[key] = value
    else:
        raise HTTPException(status_code=422, detail="Invalid field_path")
    return data


def _item_ids_at_path(data: dict[str, Any], field_path: str) -> set[str]:
    """IDs already present in the list targeted by a manual entry."""
    try:
        container, _ = _container_for_path(data, field_path)
    except HTTPException:
        return set()
    if not isinstance(container, list):
        return set()
    return {
        str(item.get("id") or item.get("medicine_id"))
        for item in container
        if isinstance(item, dict)
    }


def _manual_value(value: Any, existing_ids: set[str]) -> Any:
    """Tag a *new* doctor-entered item with explicit provenance.

    Edits to an existing item keep its spoken source segments; only new items
    get ``source: doctor_manual`` and an empty citation list.
    """
    if isinstance(value, list):
        return [_manual_value(item, existing_ids) for item in value]
    if not isinstance(value, dict):
        return value
    item_id = str(value.get("id") or value.get("medicine_id") or "")
    if item_id and item_id in existing_ids:
        return value
    return {
        **value,
        "source_segment_ids": value.get("source_segment_ids") or [],
        "source": DOCTOR_MANUAL_SOURCE,
    }


def _card_days(duration: str | None) -> int | None:
    match = re.search(r"\d+", duration or "")
    return int(match.group()) if match else None


def _sync_card_from_note(note: SoapNote, card: CareCard) -> bool:
    """Mirror doctor-entered note facts into the card (deterministic, no LLM)."""
    changed = False
    by_id = {item.medicine_id: item for item in card.medicine_schedule}
    for medicine in note.plan.medicines:
        if medicine.id in by_id:
            continue
        card.medicine_schedule.append(
            CardMedicine(
                medicine_id=medicine.id,
                name_local=medicine.brand,
                days=_card_days(medicine.duration),
                source=(
                    DOCTOR_MANUAL_SOURCE
                    if medicine.source == DOCTOR_MANUAL_SOURCE
                    else None
                ),
            )
        )
        changed = True

    # Spoken remedies are already translated into the card during generation.
    # Only doctor-typed advice needs deterministic mirroring here.
    for item in note.plan.advice:
        if item.source != DOCTOR_MANUAL_SOURCE or not item.text:
            continue
        if item.category == "diet":
            if item.text not in card.diet:
                card.diet.append(item.text)
                changed = True
        elif item.category == "rest":
            if not card.rest:
                card.rest = item.text
                changed = True
        elif item.category == "hydration":
            if not card.hydration:
                card.hydration = item.text
                changed = True
        elif item.category == "red_flag":
            if item.text not in card.red_flags:
                card.red_flags.append(item.text)
                changed = True

    if (
        note.plan.follow_up
        and not card.follow_up
        and "plan.follow_up" in note.doctor_entered
    ):
        card.follow_up = note.plan.follow_up
        changed = True

    if changed:
        entered = set(card.doctor_entered)
        entered.update(
            f"medicine_schedule.{item.medicine_id}"
            for item in card.medicine_schedule
            if item.source == DOCTOR_MANUAL_SOURCE
        )
        card_paths = {
            "diet": "diet",
            "rest": "rest",
            "hydration": "hydration",
            "red_flag": "red_flags",
        }
        entered.update(
            card_paths[item.category]
            for item in note.plan.advice
            if item.source == DOCTOR_MANUAL_SOURCE
            and item.category in card_paths
        )
        if "plan.follow_up" in note.doctor_entered:
            entered.add("follow_up")
        card.doctor_entered = sorted(entered)
    return changed


def _latin_brand(name_local: str) -> str:
    start, end = name_local.find("("), name_local.find(")")
    return name_local[start + 1 : end] if start >= 0 and end > start else name_local


def _sync_note_from_card(card: CareCard, note: SoapNote | None) -> bool:
    """Keep the SOAP consistent when a doctor adds a medicine on the card."""
    if note is None:
        return False
    changed = False
    known = {item.id for item in note.plan.medicines}
    for item in card.medicine_schedule:
        if item.medicine_id in known:
            continue
        note.plan.medicines.append(
            Medicine(
                id=item.medicine_id,
                brand=_latin_brand(item.name_local),
                source=DOCTOR_MANUAL_SOURCE,
                source_segment_ids=[],
            )
        )
        changed = True
    card_remedy_paths = {
        "diet": "diet",
        "rest": "rest",
        "hydration": "hydration",
        "red_flags": "red_flag",
    }
    for path, category in card_remedy_paths.items():
        if path not in card.doctor_entered:
            continue
        values = getattr(card, path) or []
        if isinstance(values, str):
            values = [values]
        for index, text in enumerate(values, start=1):
            item_id = f"adv_manual_{path}_{index}"
            if any(item.id == item_id for item in note.plan.advice):
                continue
            note.plan.advice.append(
                AdviceItem(
                    id=item_id,
                    text=text,
                    category=category,
                    source_segment_ids=[],
                    source=DOCTOR_MANUAL_SOURCE,
                )
            )
            changed = True

    if (
        card.follow_up
        and not note.plan.follow_up
        and "follow_up" in card.doctor_entered
    ):
        note.plan.follow_up = card.follow_up
        note.plan.follow_up_source_segment_ids = []
        changed = True
    if changed:
        entered = set(note.doctor_entered)
        entered.add("plan.medicines")
        entered.add("plan.advice")
        if "follow_up" in card.doctor_entered:
            entered.add("plan.follow_up")
        note.doctor_entered = sorted(entered)
    return changed


def _current_flags(session: Session, consultation_id: int) -> list[SafetyFlag]:
    rows = session.exec(
        select(SafetyFlagRow)
        .where(SafetyFlagRow.consultation_id == consultation_id)
        .order_by(SafetyFlagRow.id)
    ).all()
    return [SafetyFlag.model_validate(row) for row in rows]


def _refresh_flags(
    session: Session, consultation_id: int, note: SoapNote, care_card: CareCard | None
) -> None:
    consultation = session.get(ConsultationRow, consultation_id)
    if consultation is None:
        return
    patient_row = session.get(PatientRow, consultation.patient_id)
    if patient_row is None:
        return
    segments = [
        Segment.model_validate(row)
        for row in session.exec(
            select(TranscriptSegment).where(
                TranscriptSegment.consultation_id == consultation_id
            )
        ).all()
    ]
    proposed = run_checks(
        note,
        Patient.model_validate(patient_row),
        segments,
        list(get_drugs()),
        care_card,
    )
    upsert_flags(session, consultation_id, proposed)


@router.patch("/notes/{note_id}", response_model=NoteResponse)
def patch_note(
    note_id: int, payload: NotePatch, session: Session = Depends(get_session)
) -> dict[str, Any]:
    row = session.get(NoteRow, note_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Note not found")
    consultation = session.get(ConsultationRow, row.consultation_id)
    if consultation is not None and consultation.status == "approved":
        raise HTTPException(status_code=409, detail="Approved consultations are read-only")
    before = deepcopy(row.soap_json)
    data = deepcopy(before)
    if payload.soap_json is not None:
        data = payload.soap_json
    else:
        data = _apply_patch(data, payload.field_path, payload.value, payload.remove)
    try:
        note = SoapNote.model_validate(data)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    row.soap_json = note.model_dump(mode="json")
    row.version += 1
    row.updated_at = utcnow()
    session.add(row)
    log_action(
        session,
        row.consultation_id,
        "note_edit",
        field_path=payload.field_path,
        before=before,
        after=row.soap_json,
    )
    card_row = session.exec(
        select(CareCardRow).where(CareCardRow.consultation_id == row.consultation_id)
    ).first()
    care_card = (
        CareCard.model_validate(card_row.content_json) if card_row is not None else None
    )
    _refresh_flags(session, row.consultation_id, note, care_card)
    session.commit()
    return {
        "id": row.id,
        "note": row.soap_json,
        "version": row.version,
        "flags": [f.model_dump(mode="json") for f in _current_flags(session, row.consultation_id)],
    }


@router.patch("/care-cards/{care_card_id}", response_model=CareCardResponse)
def patch_care_card(
    care_card_id: int, payload: CareCardPatch, session: Session = Depends(get_session)
) -> dict[str, Any]:
    row = session.get(CareCardRow, care_card_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Care card not found")
    consultation = session.get(ConsultationRow, row.consultation_id)
    if consultation is not None and consultation.status == "approved":
        raise HTTPException(status_code=409, detail="Approved consultations are read-only")
    before = deepcopy(row.content_json)
    data = deepcopy(before)
    if payload.content_json is not None:
        data = payload.content_json
    else:
        data = _apply_patch(data, payload.field_path, payload.value, payload.remove)
    try:
        care_card = CareCard.model_validate(data)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    row.content_json = care_card.model_dump(mode="json")
    row.version += 1  # invalidates cached TTS audio in Phase 8
    session.add(row)
    log_action(
        session,
        row.consultation_id,
        "care_card_edit",
        field_path=payload.field_path,
        before=before,
        after=row.content_json,
    )
    note_row = session.exec(
        select(NoteRow).where(NoteRow.consultation_id == row.consultation_id)
    ).first()
    note = SoapNote.model_validate(note_row.soap_json) if note_row is not None else None
    if note is not None:
        _refresh_flags(session, row.consultation_id, note, care_card)
    session.commit()
    return {
        "id": row.id,
        "care_card": row.content_json,
        "version": row.version,
        "flags": [f.model_dump(mode="json") for f in _current_flags(session, row.consultation_id)],
    }


@router.post(
    "/consultations/{consultation_id}/manual-entry",
    response_model=ManualEntryResponse,
)
def manual_entry(
    consultation_id: int,
    payload: ManualEntry,
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Fill an empty field with a doctor-entered value and explicit provenance.

    Approval is deliberately a separate call. Manual values are tagged
    ``doctor_manual`` instead of being reported as unsourced extractions, and
    note edits are mirrored into the care card deterministically.
    """
    consultation = session.get(ConsultationRow, consultation_id)
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found")
    if consultation.status == "approved":
        raise HTTPException(status_code=409, detail="Approved consultations are read-only")

    note_row = session.exec(
        select(NoteRow).where(NoteRow.consultation_id == consultation_id)
    ).first()
    card_row = session.exec(
        select(CareCardRow).where(CareCardRow.consultation_id == consultation_id)
    ).first()

    note: SoapNote | None = None
    card: CareCard | None = None
    synced = False

    if payload.target == "note":
        if note_row is None:
            raise HTTPException(status_code=404, detail="Note not found")
        before = deepcopy(note_row.soap_json)
        value = _manual_value(payload.value, _item_ids_at_path(before, payload.field_path))
        data = _apply_patch(before, payload.field_path, value, False)
        try:
            note = SoapNote.model_validate(data)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        entered = set(note.doctor_entered)
        entered.add(payload.field_path)
        note.doctor_entered = sorted(entered)
        note.missing_fields = [
            path for path in note.missing_fields if path != payload.field_path
        ]
        note_row.soap_json = note.model_dump(mode="json")
        note_row.version += 1
        note_row.updated_at = utcnow()
        session.add(note_row)
        log_action(
            session,
            consultation_id,
            "manual_entry",
            field_path=payload.field_path,
            before=before,
            after={"target": "note", "source": DOCTOR_MANUAL_SOURCE},
        )
        if card_row is not None:
            before_card = deepcopy(card_row.content_json)
            card = CareCard.model_validate(before_card)
            if _sync_card_from_note(note, card):
                card_row.content_json = card.model_dump(mode="json")
                card_row.version += 1
                session.add(card_row)
                log_action(
                    session,
                    consultation_id,
                    "care_card_synced",
                    before=before_card,
                    after=card_row.content_json,
                )
                synced = True
    else:
        if card_row is None:
            raise HTTPException(status_code=404, detail="Care card not found")
        before = deepcopy(card_row.content_json)
        value = _manual_value(payload.value, _item_ids_at_path(before, payload.field_path))
        data = _apply_patch(before, payload.field_path, value, False)
        try:
            card = CareCard.model_validate(data)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        entered = set(card.doctor_entered)
        entered.add(payload.field_path)
        card.doctor_entered = sorted(entered)
        card_row.content_json = card.model_dump(mode="json")
        card_row.version += 1  # invalidates cached TTS audio
        session.add(card_row)
        log_action(
            session,
            consultation_id,
            "manual_entry",
            field_path=payload.field_path,
            before=before,
            after={"target": "care_card", "source": DOCTOR_MANUAL_SOURCE},
        )
        if note_row is not None:
            note = SoapNote.model_validate(note_row.soap_json)
            before_note = deepcopy(note_row.soap_json)
            if _sync_note_from_card(card, note):
                note_row.soap_json = note.model_dump(mode="json")
                note_row.version += 1
                note_row.updated_at = utcnow()
                session.add(note_row)
                log_action(
                    session,
                    consultation_id,
                    "note_synced",
                    before=before_note,
                    after=note_row.soap_json,
                )

    if note is None and note_row is not None:
        note = SoapNote.model_validate(note_row.soap_json)
    if card is None and card_row is not None:
        card = CareCard.model_validate(card_row.content_json)
    if note is not None:
        _refresh_flags(session, consultation_id, note, card)
    session.commit()

    return {
        "note": note.model_dump(mode="json") if note is not None else None,
        "note_version": note_row.version if note_row is not None else None,
        "care_card": card.model_dump(mode="json") if card is not None else None,
        "care_card_version": card_row.version if card_row is not None else None,
        "flags": [
            f.model_dump(mode="json") for f in _current_flags(session, consultation_id)
        ],
        "care_card_synced": synced,
    }


@router.post("/flags/{flag_id}/resolve", response_model=SafetyFlag)
def resolve_flag(
    flag_id: int,
    payload: FlagResolveRequest,
    session: Session = Depends(get_session),
) -> SafetyFlag:
    row = session.get(SafetyFlagRow, flag_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Flag not found")
    before = {"status": row.status, "resolution_note": row.resolution_note}
    row.status = payload.action
    row.resolution_note = payload.note
    session.add(row)
    log_action(
        session,
        row.consultation_id,
        "flag_resolved",
        field_path=f"flags.{flag_id}",
        before=before,
        after={"status": row.status, "resolution_note": row.resolution_note},
    )
    session.commit()
    session.refresh(row)
    return SafetyFlag.model_validate(row)


@router.post("/consultations/{consultation_id}/approve")
def approve(
    consultation_id: int,
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    consultation = session.get(ConsultationRow, consultation_id)
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found")
    if consultation.status == "approved":
        return {"status": "approved", "approved_at": consultation.approved_at}
    open_flags = session.exec(
        select(SafetyFlagRow).where(
            SafetyFlagRow.consultation_id == consultation_id,
            SafetyFlagRow.status == "open",
        )
    ).all()
    blocking = [f for f in open_flags if f.severity == "block"]
    warnings = [f for f in open_flags if f.severity == "warn"]
    if blocking or warnings:
        raise HTTPException(
            status_code=409,
            detail=f"{len(blocking)} blocking and {len(warnings)} warning flags open",
        )
    now = utcnow()
    consultation.status = "approved"
    consultation.approved_at = now
    session.add(consultation)
    care_card_id: int | None = None
    for model in (NoteRow, CareCardRow):
        row = session.exec(
            select(model).where(model.consultation_id == consultation_id)
        ).first()
        if row is not None:
            row.status = "approved"
            session.add(row)
            if model is CareCardRow:
                care_card_id = int(row.id)
    log_action(session, consultation_id, "approved")
    session.commit()
    if care_card_id is not None:
        background_tasks.add_task(pregenerate_audio, care_card_id)
    return {"status": "approved", "approved_at": now}


@router.post("/consultations/{consultation_id}/reopen")
def reopen(
    consultation_id: int,
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Explicitly unlock an approved note/card for further doctor editing."""
    consultation = session.get(ConsultationRow, consultation_id)
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found")
    if consultation.status != "approved":
        raise HTTPException(status_code=409, detail="Only approved consultations can be reopened")

    before = {
        "status": consultation.status,
        "approved_at": consultation.approved_at.isoformat() if consultation.approved_at else None,
    }
    consultation.status = "ended"
    consultation.approved_at = None
    session.add(consultation)
    for model in (NoteRow, CareCardRow):
        row = session.exec(
            select(model).where(model.consultation_id == consultation_id)
        ).first()
        if row is not None:
            row.status = "draft"
            if model is CareCardRow:
                row.version += 1  # invalidate cached approved audio
            session.add(row)
    log_action(
        session,
        consultation_id,
        "reopened",
        before=before,
        after={"status": "ended", "approved_at": None},
    )
    session.commit()
    return {"status": "ended", "approved_at": None}


@router.get("/consultations/{consultation_id}/review", response_model=ReviewResponse)
def review(
    consultation_id: int, session: Session = Depends(get_session)
) -> dict[str, Any]:
    consultation = session.get(ConsultationRow, consultation_id)
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found")
    patient_row = session.get(PatientRow, consultation.patient_id)
    if patient_row is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    note_row = session.exec(
        select(NoteRow).where(NoteRow.consultation_id == consultation_id)
    ).first()
    card_row = session.exec(
        select(CareCardRow).where(CareCardRow.consultation_id == consultation_id)
    ).first()
    segments = session.exec(
        select(TranscriptSegment)
        .where(TranscriptSegment.consultation_id == consultation_id)
        .order_by(TranscriptSegment.seq)
    ).all()
    note = SoapNote.model_validate(note_row.soap_json) if note_row is not None else None
    card = CareCard.model_validate(card_row.content_json) if card_row is not None else None
    return {
        "consultation": Consultation.model_validate(consultation).model_dump(mode="json"),
        "patient": Patient.model_validate(patient_row).model_dump(mode="json"),
        "note_id": note_row.id if note_row else None,
        "care_card_id": card_row.id if card_row else None,
        "note": note.model_dump(mode="json") if note is not None else None,
        "care_card": card.model_dump(mode="json") if card is not None else None,
        "flags": [
            f.model_dump(mode="json") for f in _current_flags(session, consultation_id)
        ],
        "segments": [Segment.model_validate(s).model_dump(mode="json") for s in segments],
        "missing_fields": [
            item.model_dump(mode="json") for item in review_worklist(note, card)
        ],
    }


@router.get("/care-cards/{care_card_id}/whatsapp-text", response_model=WhatsAppText)
def whatsapp_text(
    care_card_id: int, session: Session = Depends(get_session)
) -> dict[str, str | None]:
    card_row = session.get(CareCardRow, care_card_id)
    if card_row is None:
        raise HTTPException(status_code=404, detail="Care card not found")
    consultation = session.get(ConsultationRow, card_row.consultation_id)
    if consultation is None or consultation.status != "approved":
        raise HTTPException(status_code=409, detail="Care card is not approved")
    patient = session.get(PatientRow, consultation.patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")

    text = build_message(CareCard.model_validate(card_row.content_json))
    log_action(
        session,
        consultation.id,
        "whatsapp_share_opened",
        field_path=f"care_cards.{care_card_id}",
        after={"characters": len(text)},
    )
    session.commit()
    return {"phone": patient.phone, "text": text}
