"""Synthetic patients only — inserted once when the table is empty."""

from __future__ import annotations

from sqlmodel import Session, select

from app.models import Patient

SYNTHETIC_PATIENTS: list[dict] = [
    {
        "name": "Ramesh Kumar",
        "age_years": 62,
        "weight_kg": 70.0,
        "sex": "male",
        "phone": "+91 90000 00001",
        "preferred_language": "hi",
        "allergies": ["penicillin"],
        "active_medicines": ["Telma 40"],
    },
    {
        "name": "Ananya Gowda",
        "age_years": 6,
        "weight_kg": 20.0,
        "sex": "female",
        "phone": "+91 90000 00002",
        "preferred_language": "kn",
        "allergies": [],
        "active_medicines": [],
    },
    {
        "name": "Lakshmi Devi",
        "age_years": 55,
        "weight_kg": 60.0,
        "sex": "female",
        "phone": "+91 90000 00003",
        "preferred_language": "hi",
        "allergies": [],
        "active_medicines": ["Crocin"],
    },
    {
        "name": "Arjun Rao",
        "age_years": 30,
        "weight_kg": 72.0,
        "sex": "male",
        "phone": "+91 90000 00004",
        "preferred_language": "en",
        "allergies": [],
        "active_medicines": [],
    },
]


def seed_patients(session: Session) -> int:
    """Seed the four demo patients if the patient table is empty.

    DECISION: sex is not specified in section 6.9; it is inferred from the
    sample names so the field is never null.
    """
    if session.exec(select(Patient)).first() is not None:
        return 0
    for data in SYNTHETIC_PATIENTS:
        session.add(Patient(**data))
    session.commit()
    return len(SYNTHETIC_PATIENTS)
