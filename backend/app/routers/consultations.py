"""Consultation lifecycle and transcript segment edits."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session

from app.db import get_session
from app.demo_scripts import load_script
from app.models import Consultation as ConsultationRow
from app.models import Patient as PatientRow
from app.models import TranscriptSegment, utcnow
from app.schemas import (
    Consultation as ConsultationRead,
)
from app.schemas import (
    ConsultationCreate,
    Segment as SegmentRead,
    SegmentPatch,
)

router = APIRouter()
segments_router = APIRouter()

_SPEAKERS = {"doctor", "patient", "unknown"}


@router.post("/consultations", response_model=ConsultationRead, status_code=201)
def create_consultation(
    payload: ConsultationCreate, session: Session = Depends(get_session)
) -> ConsultationRow:
    if session.get(PatientRow, payload.patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    if payload.demo_script_id and load_script(payload.demo_script_id) is None:
        raise HTTPException(status_code=404, detail="Demo script not found")
    consultation = ConsultationRow(
        patient_id=payload.patient_id,
        demo_script_id=payload.demo_script_id,
        status="consent_pending",
    )
    session.add(consultation)
    session.commit()
    session.refresh(consultation)
    return consultation


@router.post("/consultations/{consultation_id}/consent", response_model=ConsultationRead)
def give_consent(
    consultation_id: int, session: Session = Depends(get_session)
) -> ConsultationRow:
    consultation = session.get(ConsultationRow, consultation_id)
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found")
    if consultation.status != "consent_pending":
        raise HTTPException(status_code=409, detail="Consent already recorded")
    consultation.consent_given_at = utcnow()
    consultation.started_at = consultation.consent_given_at
    consultation.status = "recording"
    session.add(consultation)
    session.commit()
    session.refresh(consultation)
    return consultation


@router.post("/consultations/{consultation_id}/end", response_model=ConsultationRead)
def end_consultation(
    consultation_id: int, session: Session = Depends(get_session)
) -> ConsultationRow:
    consultation = session.get(ConsultationRow, consultation_id)
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found")
    if consultation.status != "recording":
        raise HTTPException(status_code=409, detail="Consultation is not recording")
    consultation.ended_at = utcnow()
    consultation.status = "ended"
    session.add(consultation)
    session.commit()
    session.refresh(consultation)
    return consultation


@segments_router.patch("/{segment_id}", response_model=SegmentRead)
def patch_segment(
    segment_id: int, payload: SegmentPatch, session: Session = Depends(get_session)
) -> TranscriptSegment:
    segment = session.get(TranscriptSegment, segment_id)
    if segment is None:
        raise HTTPException(status_code=404, detail="Segment not found")
    if payload.speaker is not None:
        if payload.speaker not in _SPEAKERS:
            raise HTTPException(status_code=422, detail="Unknown speaker")
        segment.speaker = payload.speaker
        segment.doctor_fixed = True
    if payload.text is not None:
        # DECISION: an edited segment becomes the doctor's own source text.
        segment.raw_text = payload.text
        segment.clean_text = payload.text
        segment.doctor_fixed = True
    if payload.doctor_fixed is not None:
        segment.doctor_fixed = payload.doctor_fixed
    session.add(segment)
    session.commit()
    session.refresh(segment)
    return segment
