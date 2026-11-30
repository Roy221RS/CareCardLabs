"""Doctor-review worklist for values the transcript did not supply."""

from __future__ import annotations

from typing import Any, Callable

from app.schemas import CareCard, MissingField, SoapNote

_NOTE_PATHS: tuple[tuple[str, str, str, Callable[[SoapNote], Any]], ...] = (
    ("subjective.chief_complaint", "Chief complaint", "string", lambda n: n.subjective.chief_complaint),
    ("subjective.symptoms", "Symptoms", "symptom_list", lambda n: n.subjective.symptoms),
    ("subjective.history_notes", "History notes", "string", lambda n: n.subjective.history_notes),
    ("objective.vitals", "Vitals", "vital_list", lambda n: n.objective.vitals),
    ("objective.findings", "Findings", "list", lambda n: n.objective.findings),
    ("assessment.provisional_diagnosis", "Provisional diagnosis", "string", lambda n: n.assessment.provisional_diagnosis),
    ("plan.medicines", "Medicines", "medicine_list", lambda n: n.plan.medicines),
    ("plan.lab_orders", "Lab orders", "list", lambda n: n.plan.lab_orders),
    ("plan.follow_up", "Follow-up", "string", lambda n: n.plan.follow_up),
    ("plan.advice", "Advice", "advice_list", lambda n: n.plan.advice),
)

_CARD_PATHS: tuple[tuple[str, str, str, Callable[[CareCard], Any]], ...] = (
    ("diet", "Diet", "string_list", lambda c: c.diet),
    ("rest", "Rest", "string", lambda c: c.rest),
    ("hydration", "Hydration", "string", lambda c: c.hydration),
    ("red_flags", "Warning signs", "string_list", lambda c: c.red_flags),
    ("follow_up", "Follow-up", "string", lambda c: c.follow_up),
)


# The extractor renders absent values as "Not stated". They must still appear
# in the doctor's worklist, otherwise the note looks complete while the value
# was never actually supplied.
_EMPTY_MARKERS = {"not stated", "not stated.", "n/a", "na", "none", "null", "-"}


def _empty(value: Any) -> bool:
    if value is None or value == "":
        return True
    if isinstance(value, str):
        return value.strip().lower() in _EMPTY_MARKERS
    if isinstance(value, list):
        return not value
    return False


def review_worklist(note: SoapNote | None, card: CareCard | None) -> list[MissingField]:
    """Every empty field the doctor may fill during review."""
    result: list[MissingField] = []
    if note is not None:
        for path, label, kind, getter in _NOTE_PATHS:
            if _empty(getter(note)):
                result.append(
                    MissingField(path=path, label=label, kind=kind, target="note")
                )
    if card is not None:
        for path, label, kind, getter in _CARD_PATHS:
            if _empty(getter(card)):
                result.append(
                    MissingField(path=path, label=label, kind=kind, target="care_card")
                )
    return result
