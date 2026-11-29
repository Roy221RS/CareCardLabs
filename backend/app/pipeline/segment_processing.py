"""Bridge to Member C's text pipeline.

Imports are deliberately lazy: B runs against C's stubs and later the real
implementations without changing any call sites.
"""

from __future__ import annotations

from typing import Any


def clean_segment_text(raw: str, language: str) -> str:
    from app.pipeline.cleanup import clean_text

    return clean_text(raw, language)


def detect_segment_corrections(text: str) -> list[dict[str, Any]]:
    from app.pipeline.corrections import detect_corrections

    return [
        item.model_dump() if hasattr(item, "model_dump") else dict(item)
        for item in detect_corrections(text)
    ]
