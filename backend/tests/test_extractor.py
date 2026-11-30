"""Member C — Phase 3: mock extraction, sourcing and care-card assembly."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from app.config import settings
from app.pipeline.cleanup import clean_text
from app.pipeline.missing_fields import review_worklist
from app.pipeline.extractor import (
    _build_card,
    _days,
    CardWording,
    generate_care_card,
    generate_soap,
)
from app.pipeline.sourcing import verify_sources
from app.providers.llm_mock import MockLLM
from app.schemas import DOCTOR_MANUAL_SOURCE, AdviceItem, Patient, Segment, SoapNote
from app.seed import NEUTRAL_PATIENT

_BACKEND = Path(__file__).resolve().parents[1]
_SCRIPTS = _BACKEND / "data" / "demo_scripts"
_FIXTURE = (
    _BACKEND.parent / "shared" / "fixtures" / "extraction_hinglish_fever_penicillin.json"
)


def _script(name: str) -> dict[str, Any]:
    return json.loads((_SCRIPTS / f"{name}.json").read_text(encoding="utf-8"))


def _patient() -> Patient:
    return Patient(id=1, **NEUTRAL_PATIENT)


def _segments(script: dict[str, Any]) -> list[Segment]:
    result: list[Segment] = []
    for seq, item in enumerate(script["segments"], start=1):
        confidence = float(item["confidence"])
        result.append(
            Segment(
                id=seq,
                consultation_id=1,
                seq=seq,
                speaker=item["speaker"],
                raw_text=item["text"],
                clean_text=clean_text(item["text"], item["language"]),
                language=item["language"],
                confidence=confidence,
                start_ms=(seq - 1) * 1000,
                end_ms=seq * 1000,
                flagged=confidence < settings.confidence_threshold,
                flag_reason="low_confidence" if confidence < settings.confidence_threshold else None,
                doctor_fixed=False,
                corrections=[],
            )
        )
    return result


def test_fixture_validates_against_contract() -> None:
    note = SoapNote.model_validate(json.loads(_FIXTURE.read_text(encoding="utf-8")))
    assert note.plan.medicines[1].brand == "Dolo 650"


def test_mock_soap_cites_real_segment_ids() -> None:
    script = _script("hinglish_fever_penicillin")
    note = asyncio.run(generate_soap(_segments(script), _patient()))
    assert note.subjective.symptoms[0].source_segment_ids == [1]
    assert note.objective.vitals[0].source_segment_ids == [3]
    assert note.objective.vitals[0].value == "101"
    assert note.plan.medicines[0].source_segment_ids == [4]  # Augmentin
    assert note.plan.medicines[1].source_segment_ids == [5]  # Dolo
    assert 6 not in {  # the amber segment carries no clinical data
        sid
        for item in [*note.plan.medicines, *note.objective.vitals, *note.subjective.symptoms]
        for sid in item.source_segment_ids
    }


def test_unusable_segments_are_not_sent_to_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[dict[str, Any]] = []
    real = MockLLM()

    async def recording_extract(prompt: str, payload: dict[str, Any], schema: dict[str, Any]):
        captured.append(payload)
        return await real.extract(prompt, payload, schema)

    monkeypatch.setattr(
        "app.pipeline.extractor.get_llm", lambda: _Recording(recording_extract)
    )
    script = _script("hinglish_fever_penicillin")
    asyncio.run(generate_soap(_segments(script), _patient()))
    assert [s["id"] for s in captured[0]["segments"]] == [1, 2, 3, 4, 5, 7]


class _Recording:
    def __init__(self, fn: Any) -> None:
        self.extract = fn


def test_unsourced_medicine_produces_block_flag() -> None:
    script = _script("hinglish_fever_penicillin")
    note = asyncio.run(generate_soap(_segments(script), _patient()))
    note.plan.medicines[0].source_segment_ids = []
    flags = verify_sources(note, _segments(script))
    assert any(flag.type == "unsourced" and flag.severity == "block" for flag in flags)


@pytest.mark.parametrize(
    ("duration", "expected"),
    [
        ("5 days", 5),
        ("five days", 5),
        ("three days", 3),
        ("teen din", 3),
        ("paanch din", 5),
        ("तीन दिन", 3),
        ("Dolo 650 for 3 days", 3),
        ("3 days then 5 days", None),
        ("a few days", None),
        ("three times daily", None),
        ("", None),
        (None, None),
    ],
)
def test_duration_words_are_normalized_without_guessing(
    duration: str | None, expected: int | None
) -> None:
    assert _days(duration) == expected


def test_care_card_numbers_and_schedule_come_from_soap() -> None:
    script = _script("hinglish_fever_penicillin")
    patient = _patient()
    note = asyncio.run(generate_soap(_segments(script), patient))
    card = asyncio.run(
        generate_care_card(
            note, patient, "hi", display_name=script.get("display_name")
        )
    )
    assert card.language == "hi"
    assert card.greeting == "नमस्ते रमेश जी,"
    assert [item.days for item in card.medicine_schedule] == [5, 3]
    assert card.medicine_schedule[1].morning
    assert card.medicine_schedule[1].afternoon
    assert card.medicine_schedule[1].night
    assert card.medicine_schedule[1].name_local == "डोलो 650 (Dolo 650)"
    assert "objective.findings" in note.missing_fields


def test_patient_record_fields_never_reach_soap_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Test-only values prove the guard; no such record exists in the app seed.
    patient = Patient(
        id=99,
        name="Test Only",
        age_years=62,
        weight_kg=70.0,
        sex="male",
        phone="+91 90000 00099",
        preferred_language="en",
        allergies=["penicillin"],
        active_medicines=["Telma 40"],
        is_synthetic=True,
    )
    captured: list[dict[str, Any]] = []
    real = MockLLM()

    async def recording_extract(
        prompt: str, payload: dict[str, Any], schema: dict[str, Any]
    ) -> Any:
        captured.append(payload)
        return await real.extract(prompt, payload, schema)

    monkeypatch.setattr(
        "app.pipeline.extractor.get_llm", lambda: _Recording(recording_extract)
    )
    script = _script("hinglish_fever_penicillin")
    asyncio.run(generate_soap(_segments(script), patient))
    payload_text = json.dumps(captured[0], ensure_ascii=False)
    assert "patient" not in captured[0]  # only "patient_context" is sent
    assert patient.name not in payload_text
    assert "penicillin" not in payload_text
    assert captured[0]["patient_context"]["source"] == "not_provided"
    assert captured[0]["patient_context"]["age_years"] is None
    assert captured[0]["patient_context"]["allergies"] == []


def test_cli_needs_no_synthetic_patient_lookup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    from app.pipeline.extractor import _cli

    script = {
        "language": "en",
        "display_name": "Ram",
        "segments": [
            {
                "speaker": "doctor",
                "text": "Augmentin 625 for five days",
                "language": "en",
                "confidence": 0.95,
            }
        ],
    }
    path = tmp_path / "live-script.json"
    path.write_text(json.dumps(script), encoding="utf-8")
    monkeypatch.setattr("app.pipeline.extractor.get_llm", lambda: MockLLM())
    _cli(str(path))
    output = capsys.readouterr().out
    assert "care_card" in output
    assert "Hello Ram," in output


def test_care_card_wording_prompt_never_sees_patient_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[dict[str, Any]] = []
    real = MockLLM()

    async def recording_extract(
        prompt: str, payload: dict[str, Any], schema: dict[str, Any]
    ) -> Any:
        captured.append(payload)
        return await real.extract(prompt, payload, schema)

    monkeypatch.setattr(
        "app.pipeline.extractor.get_llm", lambda: _Recording(recording_extract)
    )
    script = _script("hinglish_fever_penicillin")
    patient = _patient()
    note = asyncio.run(generate_soap(_segments(script), patient))
    captured.clear()

    card = asyncio.run(generate_care_card(note, patient, "en", display_name="Ram"))

    assert len(captured) == 1
    payload_text = json.dumps(captured[0], ensure_ascii=False)
    assert "patient" not in captured[0]
    assert patient.name not in payload_text
    assert "penicillin" not in payload_text
    assert card.greeting == "Hello Ram,"


@pytest.mark.parametrize(
    ("language", "display_name", "expected"),
    [
        ("en", "Ram", "Hello Ram,"),
        ("hi", "रमेश", "नमस्ते रमेश जी,"),
        ("kn", "ಅನನ್ಯಾ", "ನಮಸ್ಕಾರ ಅನನ್ಯಾ,"),
        ("en", None, "Hello,"),
        ("hi", None, "नमस्ते जी,"),
        ("kn", None, "ನಮಸ್ಕಾರ,"),
    ],
)
def test_greeting_uses_supplied_name_and_requested_language(
    language: str, display_name: str | None, expected: str
) -> None:
    script = _script("hinglish_fever_penicillin")
    patient = _patient()
    note = asyncio.run(generate_soap(_segments(script), patient))
    card = asyncio.run(
        generate_care_card(note, patient, language, display_name=display_name)
    )
    assert card.greeting == expected


@pytest.mark.parametrize(
    ("script_id", "language"),
    [
        ("hinglish_fever_penicillin", "hi"),
        ("kanglish_child_fever", "kn"),
        ("hinglish_duplicate_paracetamol", "hi"),
        ("hinglish_complete_soap", "hi"),
        ("kanglish_complete_soap", "kn"),
    ],
)
def test_all_demo_scripts_generate_schema_valid_output(
    script_id: str, language: str
) -> None:
    script = _script(script_id)
    patient = _patient()
    note = asyncio.run(generate_soap(_segments(script), patient))
    card = asyncio.run(generate_care_card(note, patient, language))
    SoapNote.model_validate(note.model_dump())
    assert card.medicine_schedule
    assert all(item.days is not None for item in card.medicine_schedule)


@pytest.mark.parametrize(
    ("script_id", "language"),
    [
        ("hinglish_complete_soap", "hi"),
        ("kanglish_complete_soap", "kn"),
    ],
)
def test_complete_soap_scripts_leave_no_worklist_items(
    script_id: str, language: str
) -> None:
    script = _script(script_id)
    patient = _patient()
    note = asyncio.run(generate_soap(_segments(script), patient))
    card = asyncio.run(generate_care_card(note, patient, language))

    assert review_worklist(note, card) == []


def test_card_remedies_require_transcript_or_manual_provenance() -> None:
    note = SoapNote.model_validate(json.loads(_FIXTURE.read_text(encoding="utf-8")))
    note.plan.advice = [
        AdviceItem(
            id="adv_spoken",
            text="Paani zyada piyo",
            category="diet",
            source_segment_ids=[7],
        ),
        AdviceItem(
            id="adv_invented",
            text="Eat five fruits daily",
            category="hydration",
        ),
        AdviceItem(
            id="adv_manual",
            text="Doctor-typed rest instruction",
            category="rest",
            source=DOCTOR_MANUAL_SOURCE,
        ),
    ]
    wording = CardWording(
        advice={
            "adv_spoken": "हल्का भोजन करें।",
            "adv_invented": "पाँच फल खाएँ।",
            "adv_manual": "Doctor-typed rest instruction",
        }
    )

    card = _build_card(note, "hi", wording)

    assert card.diet == ["हल्का भोजन करें।"]
    assert card.hydration is None
    assert card.rest == "Doctor-typed rest instruction"
