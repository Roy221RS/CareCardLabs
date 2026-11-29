"""Unsourced item check (block) — delegates to source-span verification."""

from __future__ import annotations

from typing import Any

from app.pipeline.sourcing import verify_sources
from app.schemas import Patient, SafetyFlagCreate, Segment, SoapNote


def check(
    note: SoapNote,
    patient: Patient,
    segments: list[Segment],
    drugs: list[dict[str, Any]],
) -> list[SafetyFlagCreate]:
    return verify_sources(note, segments)
