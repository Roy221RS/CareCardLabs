"""Patient listing endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.db import get_session
from app.models import Patient as PatientRow
from app.schemas import Patient as PatientRead

router = APIRouter()


@router.get("", response_model=list[PatientRead])
def list_patients(session: Session = Depends(get_session)) -> list[PatientRow]:
    return list(session.exec(select(PatientRow)).all())


@router.get("/{patient_id}", response_model=PatientRead)
def get_patient(patient_id: int, session: Session = Depends(get_session)) -> PatientRow:
    patient = session.get(PatientRow, patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient
