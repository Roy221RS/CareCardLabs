"""Doctor-review worklist behaviour (Member B/C integration)."""

from __future__ import annotations

from app.pipeline.missing_fields import review_worklist
from app.schemas import Assessment, CareCard, Objective, Plan, SoapNote, Subjective


def test_not_stated_values_are_still_missing() -> None:
    note = SoapNote(
        subjective=Subjective(chief_complaint="Not stated"),
        objective=Objective(),
        assessment=Assessment(),
        plan=Plan(),
    )
    card = CareCard(language="en", rest="Not stated.")

    paths = {item.path for item in review_worklist(note, card)}
    assert "subjective.chief_complaint" in paths
    assert "rest" in paths


def test_filled_values_are_not_listed_as_missing() -> None:
    note = SoapNote(
        subjective=Subjective(chief_complaint="Chest pain"),
        objective=Objective(),
        assessment=Assessment(),
        plan=Plan(),
    )
    card = CareCard(language="en", rest="Sleep well")

    paths = {item.path for item in review_worklist(note, card)}
    assert "subjective.chief_complaint" not in paths
    assert "rest" not in paths
