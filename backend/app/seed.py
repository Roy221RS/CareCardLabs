"""Neutral patient values for offline tests — never inserted at startup.

The API used to seed a placeholder patient so the demo had something to
select. Patients are now entered in the UI, so this module only supplies a
clinical-neutral fixture for unit tests that need a Patient object.
"""

from __future__ import annotations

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
