"""One neutral demo patient — no fabricated clinical facts.

The API still needs a patient row for the offline demo flow, but that row is
an intentionally empty placeholder. Age, weight, sex, allergies and active
medicines are ``None``/empty, so no invented clinical data can reach a report,
a safety check or an LLM prompt.
"""

from __future__ import annotations

from sqlmodel import Session, select

from app.models import Patient

NEUTRAL_PATIENT: dict = {
    "name": "Patient",
    "age_years": None,
    "weight_kg": None,
    "sex": None,
    "phone": None,
    "preferred_language": "en",
    "allergies": [],
    "active_medicines": [],
    "is_synthetic": True,
}


def seed_patients(session: Session) -> int:
    """Seed the empty placeholder once when the patient table is empty."""
    if session.exec(select(Patient)).first() is not None:
        return 0
    session.add(Patient(**NEUTRAL_PATIENT))
    session.commit()
    return 1
