"""Deterministic safety checks (plan .md section 6.6 acceptance criteria)."""

from app.pipeline.drug_matcher import get_drugs
from app.safety.allergy import check as allergy_check
from app.safety.duplicate_salt import check as duplicate_salt_check
from app.safety.engine import run_checks
from app.safety.low_confidence import check as low_confidence_check
from app.safety.paediatric_dose import check as paediatric_dose_check
from app.safety.unclear_drug import check as unclear_drug_check
from app.schemas import (
    Assessment,
    CareCard,
    CardMedicine,
    Medicine,
    Objective,
    Patient,
    Plan,
    Segment,
    SoapNote,
    Subjective,
)

DRUGS = list(get_drugs())
NO_SEGMENTS: list[Segment] = []


def patient(**overrides) -> Patient:
    """Test-only patient values; the app seed has no clinical facts."""
    values: dict = {
        "id": 1,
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
    values.update(overrides)
    return Patient.model_validate(values)


def note(*medicines: Medicine) -> SoapNote:
    return SoapNote(
        subjective=Subjective(),
        objective=Objective(),
        assessment=Assessment(),
        plan=Plan(medicines=list(medicines)),
    )


def medicine(brand: str, **kwargs) -> Medicine:
    return Medicine(
        id="med1", brand=brand, source_segment_ids=[1], duration="3 days", **kwargs
    )


def segment(segment_id: int, text: str, confidence: float) -> Segment:
    return Segment(
        id=segment_id,
        consultation_id=1,
        seq=segment_id,
        speaker="doctor",
        raw_text=text,
        clean_text=text,
        language="en",
        confidence=confidence,
        start_ms=0,
        end_ms=1000,
        flagged=confidence < 0.75,
        flag_reason=None,
        doctor_fixed=False,
        corrections=[],
    )


def test_allergy_flag_for_penicillin_patient() -> None:
    item = medicine(
        "Augmentin 625", strength="625 mg", dose="1 tablet", frequency="twice daily"
    )
    flags = allergy_check(note(item), patient(allergies=["penicillin"]), NO_SEGMENTS, DRUGS)
    assert any(f.type == "allergy" and f.severity == "block" for f in flags)


def test_duplicate_salt_flag_against_active_medicine() -> None:
    item = medicine("Dolo 650", strength="650 mg", dose="1 tablet")
    flags = duplicate_salt_check(note(item), patient(active_medicines=["Crocin"]), NO_SEGMENTS, DRUGS)
    assert any(f.type == "duplicate_salt" and f.severity == "block" for f in flags)


def test_paediatric_dose_flag_for_adult_tablet() -> None:
    item = medicine("Dolo 650", strength="650 mg", dose="1 tablet")
    flags = paediatric_dose_check(note(item), patient(age_years=6, weight_kg=20.0), NO_SEGMENTS, DRUGS)
    assert any(f.type == "paediatric_dose" and f.severity == "block" for f in flags)


def test_no_paediatric_flag_for_weight_based_suspension() -> None:
    item = medicine("Calpol 250 Suspension", dose="5 ml")
    flags = paediatric_dose_check(note(item), patient(age_years=6, weight_kg=20.0), NO_SEGMENTS, DRUGS)
    assert flags == []


def test_unmatched_drug_name_is_flagged() -> None:
    flags = unclear_drug_check(note(medicine("Mystery 999")), patient(), NO_SEGMENTS, DRUGS)
    assert any(f.type == "unclear_drug" and f.severity == "block" for f in flags)


def test_care_card_day_mismatch_is_flagged() -> None:
    item = medicine("Dolo 650", strength="650 mg", dose="1 tablet")
    card = CareCard(
        language="hi",
        medicine_schedule=[
            CardMedicine(
                medicine_id="med1", name_local="डोलो 650", morning=True, days=5
            )
        ],
    )
    flags = run_checks(
        note(item),
        patient(),
        [segment(1, "Dolo 650 after food", 0.95)],
        DRUGS,
        card,
    )
    assert any(f.type == "care_card_mismatch" and f.severity == "block" for f in flags)


def test_low_confidence_citation_is_flagged() -> None:
    item = medicine("Dolo 650", strength="650 mg", dose="1 tablet")
    flags = low_confidence_check(
        note(item), patient(), [segment(1, "Dolo 650", 0.62)], DRUGS
    )
    assert any(f.type == "low_confidence" and f.severity == "block" for f in flags)


def test_missing_core_fields_are_warnings() -> None:
    item = Medicine(id="med1", brand="Dolo 650", source_segment_ids=[1])
    flags = run_checks(
        note(item), patient(), [segment(1, "Dolo 650", 0.95)], DRUGS
    )
    assert any(f.type == "missing_core" and f.severity == "warn" for f in flags)
