"""Read-only dashboard list endpoints for the frontend shell (Phase A0)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from app.db import get_session
from app.models import CareCard as CareCardRow
from app.models import Consultation as ConsultationRow
from app.models import Note as NoteRow
from app.schemas import ClinicalNoteSummary, Consultation

router = APIRouter()


@router.get("/consultations", response_model=list[Consultation])
def list_consultations(session: Session = Depends(get_session)) -> list[Consultation]:
    """Return stored consultations, newest first, for the Consultations page."""
    rows = session.exec(
        select(ConsultationRow).order_by(ConsultationRow.id.desc())
    ).all()
    return [Consultation.model_validate(row) for row in rows]


@router.get("/clinical-notes", response_model=list[ClinicalNoteSummary])
def list_clinical_notes(
    session: Session = Depends(get_session),
) -> list[ClinicalNoteSummary]:
    """Return one summary row per consultation that has a generated note."""
    notes = session.exec(
        select(NoteRow).order_by(NoteRow.updated_at.desc(), NoteRow.id.desc())
    ).all()
    summaries: list[ClinicalNoteSummary] = []
    for note in notes:
        consultation = session.get(ConsultationRow, note.consultation_id)
        if consultation is None or consultation.id is None or note.id is None:
            continue
        card = session.exec(
            select(CareCardRow)
            .where(CareCardRow.consultation_id == consultation.id)
            .order_by(CareCardRow.id.desc())
        ).first()
        summaries.append(
            ClinicalNoteSummary(
                consultation_id=consultation.id,
                patient_id=consultation.patient_id,
                note_id=note.id,
                note_status=note.status,
                note_version=note.version,
                note_updated_at=note.updated_at,
                care_card_id=card.id if card else None,
                care_card_status=card.status if card else None,
                care_card_language=card.language if card else None,
                care_card_version=card.version if card else None,
                approved_at=consultation.approved_at,
            )
        )
    return summaries
