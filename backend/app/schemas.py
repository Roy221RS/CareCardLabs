"""Pydantic API schemas — shared contract (plan .md section 14.2)."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

# Provenance tag for values a doctor typed during review. These values are
# real, but they are not spoken in the transcript, so they must not be treated
# as unsourced extractions.
DOCTOR_MANUAL_SOURCE = "doctor_manual"

PatientLanguage = Literal["hi", "kn", "en"]
PatientSex = Literal["male", "female", "other"]


def _clean_string_list(values: list[str] | None) -> list[str]:
    cleaned: list[str] = []
    for value in values or []:
        item = value.strip()
        if item and item not in cleaned:
            cleaned.append(item)
    return cleaned


def _validate_phone(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    digits = cleaned.replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    if not re.fullmatch(r"\+?\d{7,15}", digits):
        raise ValueError("Use a fictional phone number such as +91 90000 00001")
    return cleaned


def _validate_string_list(value: list[str] | None) -> list[str] | None:
    if value is None:
        return None
    cleaned = _clean_string_list(value)
    if len(cleaned) > 20:
        raise ValueError("Use 20 items or fewer")
    if any(len(item) > 120 for item in cleaned):
        raise ValueError("Each item must be 120 characters or fewer")
    return cleaned


class Patient(BaseModel):
    """Patient response shape; A generates frontend types from this."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    age_years: int | None = None
    weight_kg: float | None = None
    sex: PatientSex | None = None
    phone: str | None = None
    preferred_language: PatientLanguage
    allergies: list[str] = []
    active_medicines: list[str] = []
    is_synthetic: bool
    is_demo: bool = False


class PatientCreate(BaseModel):
    """Doctor-entered patient. Clinical facts are never inferred or invented."""

    name: str
    age_years: int | None = None
    weight_kg: float | None = None
    sex: PatientSex | None = None
    phone: str | None = None
    preferred_language: PatientLanguage = "en"
    allergies: list[str] = []
    active_medicines: list[str] = []

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name is required")
        if len(cleaned) > 120:
            raise ValueError("Name must be 120 characters or fewer")
        return cleaned

    @field_validator("age_years")
    @classmethod
    def _age_range(cls, value: int | None) -> int | None:
        if value is not None and not 0 <= value <= 120:
            raise ValueError("Age must be between 0 and 120")
        return value

    @field_validator("weight_kg")
    @classmethod
    def _weight_range(cls, value: float | None) -> float | None:
        if value is not None and not 0 < value <= 300:
            raise ValueError("Weight must be between 0 and 300 kg")
        return value

    @field_validator("phone")
    @classmethod
    def _phone_value(cls, value: str | None) -> str | None:
        return _validate_phone(value)

    @field_validator("allergies", "active_medicines")
    @classmethod
    def _clean_lists(cls, value: list[str]) -> list[str]:
        return _validate_string_list(value) or []


class PatientUpdate(BaseModel):
    """Partial patient edit; server-owned flags can never be changed here."""

    name: str | None = None
    age_years: int | None = None
    weight_kg: float | None = None
    sex: PatientSex | None = None
    phone: str | None = None
    preferred_language: PatientLanguage | None = None
    allergies: list[str] | None = None
    active_medicines: list[str] | None = None

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name cannot be blank")
        if len(cleaned) > 120:
            raise ValueError("Name must be 120 characters or fewer")
        return cleaned

    @field_validator("age_years")
    @classmethod
    def _age_range(cls, value: int | None) -> int | None:
        if value is not None and not 0 <= value <= 120:
            raise ValueError("Age must be between 0 and 120")
        return value

    @field_validator("weight_kg")
    @classmethod
    def _weight_range(cls, value: float | None) -> float | None:
        if value is not None and not 0 < value <= 300:
            raise ValueError("Weight must be between 0 and 300 kg")
        return value

    @field_validator("phone")
    @classmethod
    def _phone_value(cls, value: str | None) -> str | None:
        return _validate_phone(value)

    @field_validator("allergies", "active_medicines")
    @classmethod
    def _clean_lists(cls, value: list[str] | None) -> list[str] | None:
        return _validate_string_list(value)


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
    language: str | None
    segment_count: int


class Symptom(BaseModel):
    id: str
    name: str
    duration: str | None = None
    source_segment_ids: list[int] = []
    source: str | None = None


class Vital(BaseModel):
    id: str
    name: str
    value: str
    unit: str | None = None
    source_segment_ids: list[int] = []
    source: str | None = None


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


class AdviceItem(BaseModel):
    """A doctor-spoken (or doctor-entered) non-drug instruction.

    ``source_segment_ids`` is required for speech-derived advice. Manual
    entries carry ``source="doctor_manual"`` and an empty citation list.
    """

    id: str
    text: str
    category: Literal[
        "diet", "rest", "hydration", "red_flag", "follow_up", "general"
    ] = "general"
    source_segment_ids: list[int] = []
    source: str | None = None


class Plan(BaseModel):
    medicines: list[Medicine] = []
    lab_orders: list[dict[str, Any]] = []
    follow_up: str | None = None
    follow_up_source_segment_ids: list[int] = []
    advice: list[AdviceItem] = []

    @field_validator("advice", mode="before")
    @classmethod
    def _coerce_legacy_advice(cls, value: Any) -> Any:
        """Old fixtures used plain strings; keep them readable but unsourced."""
        if not isinstance(value, list):
            return value
        result: list[Any] = []
        for index, item in enumerate(value, start=1):
            if isinstance(item, str):
                result.append(
                    {
                        "id": f"adv_legacy_{index}",
                        "text": item,
                        "category": "general",
                        "source_segment_ids": [],
                    }
                )
            else:
                result.append(item)
        return result


class SoapNote(BaseModel):
    subjective: Subjective
    objective: Objective
    assessment: Assessment
    plan: Plan
    missing_fields: list[str] = []
    # Dotted paths the doctor filled in during review. Distinct from an
    # "unsourced" flag: the value is explicitly attributed to the doctor.
    doctor_entered: list[str] = []


class CardMedicine(BaseModel):
    medicine_id: str
    name_local: str
    morning: bool = False
    afternoon: bool = False
    night: bool = False
    food: str | None = None
    days: int | None = None
    instruction_local: str | None = None
    source: str | None = None


class CareCard(BaseModel):
    language: str
    greeting: str | None = None
    medicine_schedule: list[CardMedicine] = []
    diet: list[str] = []
    rest: str | None = None
    hydration: str | None = None
    red_flags: list[str] = []
    follow_up: str | None = None
    doctor_entered: list[str] = []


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


class MissingField(BaseModel):
    """An empty clinical field the doctor can fill during review."""

    path: str
    label: str
    kind: str
    target: Literal["note", "care_card"]


class ManualEntry(BaseModel):
    """A doctor-entered value with fixed ``doctor_manual`` provenance."""

    target: Literal["note", "care_card"]
    field_path: str
    value: Any


class ManualEntryResponse(BaseModel):
    note: SoapNote | None
    note_version: int | None
    care_card: CareCard | None
    care_card_version: int | None
    flags: list[SafetyFlag]
    care_card_synced: bool = False


class ReviewResponse(BaseModel):
    consultation: Consultation
    patient: Patient
    note_id: int | None
    care_card_id: int | None
    note: SoapNote | None
    care_card: CareCard | None
    flags: list[SafetyFlag]
    segments: list[Segment]
    missing_fields: list[MissingField] = []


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
    phone: str | None
    text: str
