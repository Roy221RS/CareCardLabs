"""Shared live/demo transcript ingestion.

Runs cleanup, correction detection and drug tagging before persisting a segment,
so both demo replay (WebSocket) and live/pasted input produce identical rows.
"""

from __future__ import annotations

from typing import Any, Iterable

from sqlalchemy import func
from sqlmodel import Session, select

from app.config import settings
from app.models import TranscriptSegment
from app.pipeline.segment_processing import clean_segment_text, detect_segment_corrections
from app.pipeline.segment_tags import medicine_tags
from app.schemas import Segment


def next_seq(session: Session, consultation_id: int) -> int:
    last = session.exec(
        select(func.max(TranscriptSegment.seq)).where(
            TranscriptSegment.consultation_id == consultation_id
        )
    ).first()
    return int(last or 0) + 1


def as_items(items: Iterable[Any]) -> list[dict[str, Any]]:
    """Accept STTSegment models, dicts or plain objects from C's providers."""
    result: list[dict[str, Any]] = []
    for item in items:
        if hasattr(item, "model_dump"):
            data = item.model_dump()
        elif hasattr(item, "dict"):
            data = item.dict()
        elif isinstance(item, dict):
            data = dict(item)
        else:
            data = {
                name: getattr(item, name)
                for name in (
                    "speaker", "text", "language", "confidence", "start_ms", "end_ms"
                )
                if hasattr(item, name)
            }
        result.append(data)
    return result


def persist_segments(
    session: Session,
    consultation_id: int,
    items: list[dict[str, Any]],
    *,
    seq_start: int = 1,
) -> list[dict[str, Any]]:
    """Persist raw items and return contract-shaped WebSocket messages."""
    messages: list[dict[str, Any]] = []
    for offset, item in enumerate(items):
        seq = seq_start + offset
        raw_text = str(item.get("text", ""))
        language = str(item.get("language") or "mixed")
        confidence = float(item.get("confidence", 1.0))
        clean_text = clean_segment_text(raw_text, language)
        corrections = detect_segment_corrections(clean_text)
        flagged = confidence < settings.confidence_threshold
        start_ms = int(item.get("start_ms", (seq - 1) * 1000))
        end_ms = int(item.get("end_ms", start_ms + 1000))

        segment = TranscriptSegment(
            consultation_id=consultation_id,
            seq=seq,
            speaker=str(item.get("speaker") or "unknown"),
            raw_text=raw_text,
            clean_text=clean_text,
            language=language,
            confidence=confidence,
            start_ms=start_ms,
            end_ms=end_ms,
            flagged=flagged,
            flag_reason="low_confidence" if flagged else None,
            doctor_fixed=bool(item.get("doctor_fixed", False)),
            corrections=corrections,
        )
        session.add(segment)
        session.commit()
        session.refresh(segment)

        tags = medicine_tags(clean_text, int(segment.id))
        if corrections:
            tags.append(
                {
                    "kind": "correction",
                    "value": corrections[-1].get("final"),
                    "segment_id": segment.id,
                }
            )
        if flagged:
            tags.append(
                {
                    "kind": "unclear_audio",
                    "value": "low confidence",
                    "segment_id": segment.id,
                }
            )
        messages.append(
            {
                "type": "segment",
                "segment": Segment.model_validate(segment).model_dump(mode="json"),
                "tags": tags,
            }
        )
    return messages
