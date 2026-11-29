"""Pydantic API schemas — shared contract (plan .md section 14.2)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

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


class ClinicalNoteSummary(BaseModel):
    """Dashboard list row for a note and its latest care card (Member B A0)."""

    model_config = ConfigDict(from_attributes=True)

    consultation_id: int
    patient_id: int
    note_id: int
    note_status: str
    note_version: int
    note_updated_at: datetime
    care_card_id: int | None = None
    care_card_status: str | None = None
    care_card_language: str | None = None
    care_card_version: int | None = None
    approved_at: datetime | None = None


class ConsultationCreate(BaseModel):
    patient_id: int
    demo_script_id: str | None = None


class TranscriptPaste(BaseModel):
    """Dictation-pane fallback (plan .md section 6.12)."""

    text: str


class DrugMatch(BaseModel):
    """Drug-matcher response used to resolve spoken brand names."""

    brand: str
    generic_salts: list[str]
    strength: str | None
    score: float
    candidates: list[str]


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


class Symptom(BaseModel):
    id: str
    name: str
    duration: str | None = None
    source_segment_ids: list[int] = []


class Vital(BaseModel):
    id: str
    name: str
    value: str
    unit: str | None = None
    source_segment_ids: list[int] = []


class Subjective(BaseModel):
    chief_complaint: str | None = None
    symptoms: list[Symptom] = []
    history_notes: str | None = None


class Objective(BaseModel):
    vitals: list[Vital] = []
    findings: list[dict[str, Any]] = []


class Icd10Suggestion(BaseModel):
    code: str
    label: str
    is_suggestion: bool = True


class Assessment(BaseModel):
    provisional_diagnosis: str | None = None
    icd10_suggested: Icd10Suggestion | None = None
    source_segment_ids: list[int] = []


class MedicineCorrection(BaseModel):
    field: str
    previous: str
    final: str


class Medicine(BaseModel):
    id: str
    brand: str
    generic: str | None = None
    strength: str | None = None
    dose: str | None = None
    frequency: str | None = None
    timing: str | None = None
    duration: str | None = None
    corrected: MedicineCorrection | None = None
    # DECISION: explicit confirmation state for the "correction" warn flag.
    correction_confirmed: bool = False
    source_segment_ids: list[int] = []
    source: str | None = None


class Plan(BaseModel):
    medicines: list[Medicine] = []
    lab_orders: list[dict[str, Any]] = []
    follow_up: str | None = None
    advice: list[str] = []


class SoapNote(BaseModel):
    subjective: Subjective
    objective: Objective
    assessment: Assessment
    plan: Plan
    missing_fields: list[str] = []


class CardMedicine(BaseModel):
    medicine_id: str
    name_local: str
    morning: bool = False
    afternoon: bool = False
    night: bool = False
    food: str | None = None
    days: int | None = None
    instruction_local: str | None = None


class CareCard(BaseModel):
    language: str
    greeting: str | None = None
    medicine_schedule: list[CardMedicine] = []
    diet: list[str] = []
    rest: str | None = None
    hydration: str | None = None
    red_flags: list[str] = []
    follow_up: str | None = None


class SafetyFlagCreate(BaseModel):
    type: str
    severity: str
    message: str
    related_item_id: str | None = None


class SafetyFlag(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    consultation_id: int
    type: str
    severity: str
    message: str
    related_item_id: str | None
    status: str
    resolution_note: str | None


class GenerateRequest(BaseModel):
    care_card_language: Literal["hi", "kn", "en"]


class GenerateResponse(BaseModel):
    note_id: int
    care_card_id: int
    note: SoapNote
    care_card: CareCard
    flags: list[SafetyFlag]


class ReviewResponse(BaseModel):
    consultation: Consultation
    patient: Patient
    note_id: int | None
    care_card_id: int | None
    note: SoapNote | None
    care_card: CareCard | None
    flags: list[SafetyFlag]
    segments: list[Segment]


class NotePatch(BaseModel):
    soap_json: dict[str, Any] | None = None
    field_path: str | None = None
    value: Any | None = None
    remove: bool = False


class CareCardPatch(BaseModel):
    content_json: dict[str, Any] | None = None
    field_path: str | None = None
    value: Any | None = None
    remove: bool = False


class NoteResponse(BaseModel):
    id: int
    note: SoapNote
    version: int
    flags: list[SafetyFlag]


class CareCardResponse(BaseModel):
    id: int
    care_card: CareCard
    version: int
    flags: list[SafetyFlag]


class FlagResolveRequest(BaseModel):
    action: Literal["resolved", "acknowledged"]
    note: str | None = None


class WhatsAppText(BaseModel):
    phone: str
    text: str
