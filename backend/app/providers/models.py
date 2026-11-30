"""Shared provider data models.

Kept separate from the provider factories so internal modules can import the
schema even when tests replace ``app.providers.base`` with a stand-in.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class STTSegment(BaseModel):
    speaker: Literal["doctor", "patient", "unknown"]
    text: str
    language: Literal["hi", "kn", "en", "mixed"]
    confidence: float
    start_ms: int
    end_ms: int
