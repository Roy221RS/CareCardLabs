"""Patient endpoints — doctor-entered local records only."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.db import get_session
from app.models import Patient as PatientRow
from app.schemas import Patient as PatientRead
from app.schemas import PatientCreate, PatientUpdate

router = APIRouter()


@router.get("", response_model=list[PatientRead])
def list_patients(session: Session = Depends(get_session)) -> list[PatientRow]:
    """Only doctor-entered records appear in the pick list.

    Legacy demo rows remain in the database so earlier consultations keep
    their patient context, but they are no longer presented as choices.
    """
    return list(
        session.exec(
            select(PatientRow).where(PatientRow.is_demo == False)  # noqa: E712
        ).all()
    )


@router.post("", response_model=PatientRead, status_code=201)
def create_patient(
    payload: PatientCreate, session: Session = Depends(get_session)
) -> PatientRow:
    row = PatientRow(
        **payload.model_dump(),
        is_synthetic=True,
        is_demo=False,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


@router.get("/{patient_id}", response_model=PatientRead)
def get_patient(patient_id: int, session: Session = Depends(get_session)) -> PatientRow:
    patient = session.get(PatientRow, patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@router.patch("/{patient_id}", response_model=PatientRead)
def update_patient(
    patient_id: int,
    payload: PatientUpdate,
    session: Session = Depends(get_session),
) -> PatientRow:
    patient = session.get(PatientRow, patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(patient, field, value)
    session.add(patient)
    session.commit()
    session.refresh(patient)
    return patient
