"""Structured SOAP + care-card extraction (Member C, plan section 9 phase 3).

The LLM only writes clinical *content* and local-language wording. Numbers,
brand names and schedule flags are filled by the code below, and every item
carries source segment IDs resolved by the provider.
"""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any, Callable, TypeVar

from pydantic import BaseModel

from app.config import settings
from app.pipeline.cleanup import clean_text
from app.providers.base import get_llm
from app.schemas import CardMedicine, CareCard, Patient, Segment, SoapNote

_PROMPTS = Path(__file__).resolve().parent / "prompts"
_SOAP_PROMPT = (_PROMPTS / "extract_soap.md").read_text(encoding="utf-8")
_CARD_PROMPT = (_PROMPTS / "care_card.md").read_text(encoding="utf-8")

T = TypeVar("T")

_CARD_WORDING_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "greeting": {"type": "string"},
        "diet": {"type": "array", "items": {"type": "string"}},
        "rest": {"type": "string"},
        "hydration": {"type": "string"},
        "red_flags": {"type": "array", "items": {"type": "string"}},
        "follow_up": {"type": "string"},
        "instructions": {
            "type": "object",
            "additionalProperties": {"type": "string"},
        },
    },
    "required": [
        "greeting", "diet", "rest", "hydration", "red_flags", "follow_up",
        "instructions",
    ],
}


class CardWording(BaseModel):
    greeting: str | None = None
    diet: list[str] = []
    rest: str | None = None
    hydration: str | None = None
    red_flags: list[str] = []
    follow_up: str | None = None
    instructions: dict[str, str] = {}


_LOCAL_BRANDS: dict[str, dict[str, str]] = {
    "Dolo 650": {"hi": "डोलो 650", "kn": "ಡೊಲೊ 650"},
    "Crocin": {"hi": "क्रोसिन", "kn": "ಕ್ರೊಸಿನ್"},
    "Augmentin 625": {"hi": "ऑगमेंटिन 625", "kn": "ಆಗ್ಮೆಂಟಿನ್ 625"},
    "Pan-D": {"hi": "पैन-डी", "kn": "ಪ್ಯಾನ್-ಡಿ"},
    "Telma 40": {"hi": "टेल्मा 40", "kn": "ಟೆಲ್ಮಾ 40"},
    "Azithral 500": {"hi": "अज़िथ्रल 500", "kn": "ಅಜಿಥ್ರಲ್ 500"},
    "Calpol 250 Suspension": {
        "hi": "कैल्पोल 250 सस्पेंशन",
        "kn": "ಕ್ಯಾಲ್ಪೋಲ್ 250 ಸಸ್ಪೆನ್ಷನ್",
    },
}

_FREQUENCY_SLOTS: tuple[tuple[tuple[str, ...], tuple[bool, bool, bool]], ...] = (
    (("once daily", "once a day", "od", "one time"), (True, False, False)),
    (("twice daily", "two times", "bd"), (True, False, True)),
    (("thrice daily", "three times", "tid"), (True, True, True)),
    (("four times", "qid"), (True, True, True)),
)

_GENERIC_INSTRUCTION = {
    "hi": "डॉक्टर के बताए अनुसार लें।",
    "kn": "ವೈದ್ಯರು ಹೇಳಿದಂತೆ ತೆಗೆದುಕೊಳ್ಳಿ.",
    "en": "Take as directed by your doctor.",
}


async def _validated_extract(
    prompt: str,
    payload: dict[str, Any],
    schema: dict[str, Any],
    validator: Callable[[Any], T],
) -> T:
    llm = get_llm()  # let provider/config errors propagate (B maps to 503)
    current = payload
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            data = await llm.extract(prompt, current, schema)
            return validator(data)
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                current = {**current, "validation_error": str(exc)}
    raise ValueError("Could not generate notes — retry") from last_error


def _usable_segments(segments: list[Segment]) -> list[Segment]:
    # B filters before calling; repeat the rule so CLI/direct callers are safe.
    return [segment for segment in segments if segment.doctor_fixed or not segment.flagged]


async def generate_soap(segments: list[Segment], patient: Patient) -> SoapNote:
    """Return a schema-valid SOAP note; unusable segments are never sent."""
    usable = _usable_segments(segments)
    payload: dict[str, Any] = {
        "kind": "soap",
        "patient": patient.model_dump(mode="json"),
        "segments": [segment.model_dump(mode="json") for segment in usable],
    }
    return await _validated_extract(
        _SOAP_PROMPT, payload, SoapNote.model_json_schema(), SoapNote.model_validate
    )


def _slots(frequency: str | None) -> tuple[bool, bool, bool]:
    text = (frequency or "").lower()
    for needles, slots in _FREQUENCY_SLOTS:
        if any(needle in text for needle in needles):
            return slots
    match = re.search(r"(\d+)\s*times?", text)
    if match:
        count = int(match.group(1))
        return (count >= 1, count >= 2, count >= 3)
    return (False, False, False)


def _days(duration: str | None) -> int | None:
    match = re.search(r"\d+", duration or "")
    return int(match.group()) if match else None


def _food(timing: str | None) -> str | None:
    text = (timing or "").lower()
    if "after" in text:
        return "after"
    if "before" in text or "empty" in text:
        return "before"
    return None


def _local_name(brand: str, language: str) -> str:
    local = _LOCAL_BRANDS.get(brand, {}).get(language)
    return f"{local} ({brand})" if local else brand


def _build_card(
    note: SoapNote, language: str, wording: CardWording
) -> CareCard:
    schedule: list[CardMedicine] = []
    for medicine in note.plan.medicines:
        morning, afternoon, night = _slots(medicine.frequency)
        schedule.append(
            CardMedicine(
                medicine_id=medicine.id,
                name_local=_local_name(medicine.brand, language),
                morning=morning,
                afternoon=afternoon,
                night=night,
                food=_food(medicine.timing),
                days=_days(medicine.duration),
                instruction_local=wording.instructions.get(medicine.id)
                or _GENERIC_INSTRUCTION.get(language, _GENERIC_INSTRUCTION["en"]),
            )
        )
    return CareCard(
        language=language,
        greeting=wording.greeting,
        medicine_schedule=schedule,
        diet=wording.diet,
        rest=wording.rest,
        hydration=wording.hydration,
        red_flags=wording.red_flags,
        follow_up=wording.follow_up or note.plan.follow_up,
    )


async def generate_care_card(
    note: SoapNote, patient: Patient, language: str
) -> CareCard:
    """LLM writes wording only; code fills names, numbers and the schedule."""
    payload: dict[str, Any] = {
        "kind": "care_card",
        "patient": patient.model_dump(mode="json"),
        "note": note.model_dump(mode="json"),
        "language": language,
    }
    wording = await _validated_extract(
        _CARD_PROMPT, payload, _CARD_WORDING_SCHEMA, CardWording.model_validate
    )
    return _build_card(note, language, wording)


def _cli(script_path: str) -> None:
    """Run extraction without the API:
    python -m app.pipeline.extractor data/demo_scripts/<script>.json
    """
    from app.seed import SYNTHETIC_PATIENTS

    data = json.loads(Path(script_path).read_text(encoding="utf-8"))
    patient_data = next(
        item
        for item in SYNTHETIC_PATIENTS
        if item["name"] == data.get("patient_name")
    )
    patient = Patient(id=1, is_synthetic=True, **patient_data)
    segments: list[Segment] = []
    for seq, item in enumerate(data.get("segments", []), start=1):
        confidence = float(item.get("confidence", 1.0))
        segments.append(
            Segment(
                id=seq,
                consultation_id=1,
                seq=seq,
                speaker=item.get("speaker", "unknown"),
                raw_text=item["text"],
                clean_text=clean_text(item["text"], item.get("language", "mixed")),
                language=item.get("language", "mixed"),
                confidence=confidence,
                start_ms=(seq - 1) * 1000,
                end_ms=seq * 1000,
                flagged=confidence < settings.confidence_threshold,
                flag_reason="low_confidence" if confidence < settings.confidence_threshold else None,
                doctor_fixed=False,
                corrections=[],
            )
        )
    note = asyncio.run(generate_soap(segments, patient))
    card = asyncio.run(
        generate_care_card(note, patient, data.get("language") or "hi")
    )
    output = json.dumps(
        {"note": note.model_dump(mode="json"), "care_card": card.model_dump(mode="json")},
        ensure_ascii=False,
        indent=2,
    )
    try:  # Windows consoles default to cp1252 and cannot print Devanagari.
        print(output)
    except UnicodeEncodeError:
        import sys

        sys.stdout.reconfigure(encoding="utf-8")
        print(output)


if __name__ == "__main__":
    import sys

    _cli(sys.argv[1])
