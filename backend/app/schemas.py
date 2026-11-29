"""Pydantic API schemas — shared contract (plan .md section 14.2)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class Patient(BaseModel):
    """Patient response shape; A generates frontend types from this."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    age_years: int
    weight_kg: float
    sex: str
    phone: str
    preferred_language: str
    allergies: list[str]
    active_medicines: list[str]
    is_synthetic: bool


class Consultation(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    status: str
    care_card_language: str | None
    detected_language: str | None
    consent_given_at: datetime | None
    started_at: datetime | None
    ended_at: datetime | None
    approved_at: datetime | None
    demo_script_id: str | None


class ConsultationCreate(BaseModel):
    patient_id: int
    demo_script_id: str | None = None


class Segment(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    consultation_id: int
    seq: int
    speaker: str
    raw_text: str
    clean_text: str
    language: str
    confidence: float
    start_ms: int
    end_ms: int
    flagged: bool
    flag_reason: str | None
    doctor_fixed: bool
    corrections: list[dict[str, Any]]


class SegmentPatch(BaseModel):
    speaker: str | None = None
    text: str | None = None
    doctor_fixed: bool | None = None


class DemoScript(BaseModel):
    id: str
    patient_name: str | None
    language: str | None
    segment_count: int
