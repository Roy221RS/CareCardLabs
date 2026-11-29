"""Consultation-scoped patient facts supplied to the extraction LLM.

Only real, explicitly supplied patient facts are sent to the model. Synthetic
demo-patient rows are deliberately withheld so they cannot leak into a report.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.schemas import Patient


class PatientContext(BaseModel):
    name: str | None = None
    age_years: int | None = None
    weight_kg: float | None = None
    sex: str | None = None
    allergies: list[str] = []
    active_medicines: list[str] = []
    source: str = "not_provided"

    @classmethod
    def from_patient(cls, patient: Patient) -> "PatientContext":
        """Use demographics only when they belong to a real patient record."""
        if patient.is_synthetic:
            return cls()
        return cls(
            name=patient.name,
            age_years=patient.age_years,
            weight_kg=patient.weight_kg,
            sex=patient.sex,
            allergies=list(patient.allergies),
            active_medicines=list(patient.active_medicines),
            source="patient_record",
        )

    @classmethod
    def from_script(cls, data: dict[str, Any]) -> "PatientContext":
        """Read an explicit patient context from a demo/live script.

        There is intentionally no lookup table: a live STT script has no
        patient record unless the caller explicitly supplies one.
        """
        raw = data.get("patient_context")
        if raw is None:
            raw = data.get("patient")
        if raw is None:
            return cls()
        return cls.model_validate(raw)

    def for_prompt(self) -> dict[str, Any]:
        """Minimal facts sent to the LLM — never the patient name.

        The greeting name is supplied separately by the caller and is built in
        code, so there is no reason to put PII in the model prompt.
        """
        return {
            "age_years": self.age_years,
            "weight_kg": self.weight_kg,
            "sex": self.sex,
            "allergies": self.allergies,
            "active_medicines": self.active_medicines,
            "source": self.source,
        }


def as_patient_context(value: Patient | PatientContext) -> PatientContext:
    if isinstance(value, PatientContext):
        return value
    return PatientContext.from_patient(value)
