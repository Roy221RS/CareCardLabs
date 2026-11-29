"""Generation endpoint: extraction, sourcing, safety flags and persistence."""

from __future__ import annotations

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
from app.routers.audio import pregenerate_audio
from app.safety.engine import run_checks, upsert_flags
from app.whatsapp_text import build_message
from app.schemas import (
    CareCard,
    CareCardPatch,
    CareCardResponse,
    Consultation,
    FlagResolveRequest,
    GenerateRequest,
    GenerateResponse,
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
                    if isinstance(item, dict) and item.get("id") == part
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
        elif isinstance(value, dict) and "id" in value:
            item_id = value["id"]
        if remove:
            container[:] = [
                item
                for item in container
                if not (isinstance(item, dict) and (item.get("id") or item.get("medicine_id")) == item_id)
            ]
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
            raise HTTPException(status_code=422, detail="List patches need an object value")
    elif isinstance(container, dict):
        if remove:
            container.pop(key, None)
        else:
            container[key] = value
    else:
        raise HTTPException(status_code=422, detail="Invalid field_path")
    return data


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
    return {
        "consultation": Consultation.model_validate(consultation).model_dump(mode="json"),
        "patient": Patient.model_validate(patient_row).model_dump(mode="json"),
        "note_id": note_row.id if note_row else None,
        "care_card_id": card_row.id if card_row else None,
        "note": note_row.soap_json if note_row else None,
        "care_card": card_row.content_json if card_row else None,
        "flags": [
            f.model_dump(mode="json") for f in _current_flags(session, consultation_id)
        ],
        "segments": [Segment.model_validate(s).model_dump(mode="json") for s in segments],
    }


@router.get("/care-cards/{care_card_id}/whatsapp-text", response_model=WhatsAppText)
def whatsapp_text(
    care_card_id: int, session: Session = Depends(get_session)
) -> dict[str, str]:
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
