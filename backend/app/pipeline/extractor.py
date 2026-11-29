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
from app.pipeline.patient_context import PatientContext, as_patient_context
from app.providers.base import get_llm
from app.schemas import (
    DOCTOR_MANUAL_SOURCE,
    AdviceItem,
    CardMedicine,
    CareCard,
    Patient,
    Segment,
    SoapNote,
)

_PROMPTS = Path(__file__).resolve().parent / "prompts"
_SOAP_PROMPT = (_PROMPTS / "extract_soap.md").read_text(encoding="utf-8")
_CARD_PROMPT = (_PROMPTS / "care_card.md").read_text(encoding="utf-8")

T = TypeVar("T")

_CARD_WORDING_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "advice": {
            "type": "object",
            "additionalProperties": {"type": "string"},
            "description": "Local wording for sourced advice ids only.",
        },
        "instructions": {
            "type": "object",
            "additionalProperties": {"type": "string"},
        },
    },
    "required": ["advice", "instructions"],
}


class CardWording(BaseModel):
    """Rephrasing only; the model never creates remedy content."""

    advice: dict[str, str] = {}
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

# The greeting is built here, never by the LLM: it must use the requested
# language and a name that was actually supplied for the card (not a synthetic
# demo patient). An absent name produces a neutral greeting.
_GREETING_TEMPLATES = {
    "en": "Hello{name},",
    "hi": "नमस्ते{name} जी,",
    "kn": "ನಮಸ್ಕಾರ{name},",
}

# LLM output is free text: "5 days", "five days", "teen din" and "तीन दिन"
# all mean the same schedule length. Unknown or ambiguous forms stay null.
_NUMBER_WORDS: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "fifteen": 15, "twenty": 20,
    "ek": 1, "do": 2, "teen": 3, "chaar": 4, "char": 4, "paanch": 5,
    "panch": 5, "chhah": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पाच": 5,
    "छह": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5,
    "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9, "ಹತ್ತು": 10,
}
_DAY_WORDS = {"day", "days", "din", "दिन", "ದಿನ"}
# Unicode word boundaries alone split Devanagari/Kannada vowel signs from their
# base letters, so keep those blocks intact as token characters.
_TOKEN_RE = re.compile(
    r"\d+|(?:[^\W\d_]|[\u0900-\u097f\u0c80-\u0cff])+", re.UNICODE
)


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


async def generate_soap(
    segments: list[Segment], patient: Patient | PatientContext
) -> SoapNote:
    """Return a schema-valid SOAP note; unusable segments are never sent.

    Only a consultation-scoped ``PatientContext`` reaches the model. Synthetic
    demo-patient rows are converted to an empty context, so their name, age,
    allergies and medicines can never leak into a live or demo report.
    """
    usable = _usable_segments(segments)
    context = as_patient_context(patient)
    payload: dict[str, Any] = {
        "kind": "soap",
        "patient_context": context.for_prompt(),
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
    """Extract a countable day length, never guessing from vague wording."""
    if not duration:
        return None
    tokens = _TOKEN_RE.findall(duration.lower())
    if not tokens:
        return None

    # A number directly attached to a day word is the strongest signal. This
    # also ignores unrelated digits such as the strength in "Dolo 650".
    adjacent: list[int] = []
    digits: list[int] = []
    for index, token in enumerate(tokens):
        value: int | None = None
        if token.isdigit():
            value = int(token)
            digits.append(value)
        else:
            value = _NUMBER_WORDS.get(token)
        if value is None:
            continue
        if index + 1 < len(tokens) and tokens[index + 1] in _DAY_WORDS:
            adjacent.append(value)

    if len(adjacent) == 1:
        return adjacent[0]
    if adjacent:
        return None  # two stated durations — do not pick one arbitrarily
    if any(token in _DAY_WORDS for token in tokens):
        return None  # e.g. "a few days" has no clear count
    if len(digits) == 1:
        return digits[0]  # backward-compatible with plain numeric durations
    return None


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


def _greeting(language: str, display_name: str | None) -> str:
    template = _GREETING_TEMPLATES.get(language, _GREETING_TEMPLATES["en"])
    name = (display_name or "").strip()
    return template.format(name=f" {name}" if name else "")


def _is_sourced(item: AdviceItem) -> bool:
    """Speech-derived or explicitly doctor-entered — never model-invented."""
    return bool(item.source_segment_ids) or item.source == DOCTOR_MANUAL_SOURCE


def _build_card(
    note: SoapNote,
    language: str,
    wording: CardWording,
    display_name: str | None = None,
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

    def advice_for(category: str) -> list[str]:
        return [
            wording.advice.get(item.id) or item.text
            for item in note.plan.advice
            if item.category == category and _is_sourced(item)
        ]

    diet = advice_for("diet")
    rest = next(iter(advice_for("rest")), None)
    hydration = next(iter(advice_for("hydration")), None)
    red_flags = advice_for("red_flag")
    follow_up = next(iter(advice_for("follow_up")), None)
    if not follow_up and note.plan.follow_up:
        # Legacy/explicit follow-up is only shown when it has a citation or was
        # entered by the doctor during review.
        if (
            note.plan.follow_up_source_segment_ids
            or "plan.follow_up" in note.doctor_entered
        ):
            follow_up = note.plan.follow_up

    return CareCard(
        language=language,
        greeting=_greeting(language, display_name),
        medicine_schedule=schedule,
        diet=diet,
        rest=rest,
        hydration=hydration,
        red_flags=red_flags,
        follow_up=follow_up,
    )


async def generate_care_card(
    note: SoapNote,
    patient: Patient | PatientContext,
    language: str,
    *,
    display_name: str | None = None,
) -> CareCard:
    """LLM writes wording only; code fills names, numbers and the schedule.

    ``display_name`` is the name spoken in the consultation. When omitted, the
    card uses a neutral greeting instead of leaking a synthetic demo name.
    """
    # The LLM never sees the Patient row: demo/allergy fields there are not part
    # of the consultation transcript and must not leak into patient-facing text.
    payload: dict[str, Any] = {
        "kind": "care_card",
        "note": note.model_dump(mode="json"),
        "language": language,
    }
    wording = await _validated_extract(
        _CARD_PROMPT, payload, _CARD_WORDING_SCHEMA, CardWording.model_validate
    )
    return _build_card(note, language, wording, display_name=display_name)


def _cli(script_path: str) -> None:
    """Run extraction without the API:
    python -m app.pipeline.extractor data/demo_scripts/<script>.json

    Scripts carry only spoken segments. No patient record is reconstructed,
    so no name, allergy or medicine can be invented from a lookup table.
    """
    data = json.loads(Path(script_path).read_text(encoding="utf-8"))
    patient = PatientContext.from_script(data)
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
        generate_care_card(
            note,
            patient,
            data.get("language") or "hi",
            display_name=data.get("display_name"),
        )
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
