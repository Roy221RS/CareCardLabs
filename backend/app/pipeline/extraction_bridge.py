"""Lazy bridge to Member C's extraction functions."""

from __future__ import annotations

from typing import Any

from app.schemas import CareCard, Patient, Segment, SoapNote


def _as_model(value: Any, model: type) -> Any:
    if isinstance(value, model):
        return value
    if hasattr(value, "model_dump"):
        return model.model_validate(value.model_dump(mode="json"))
    if hasattr(value, "dict"):
        return model.model_validate(value.dict())
    return model.model_validate(value)


async def call_generate_soap(segments: list[Segment], patient: Patient) -> SoapNote:
    from app.pipeline.extractor import generate_soap

    return _as_model(await generate_soap(segments, patient), SoapNote)


async def call_generate_care_card(
    note: SoapNote, patient: Patient, language: str
) -> CareCard:
    from app.pipeline.extractor import generate_care_card

    return _as_model(
        await generate_care_card(note, patient, language), CareCard
    )
