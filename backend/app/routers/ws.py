"""Live transcript WebSocket with demo-script replay."""

from __future__ import annotations

import asyncio
import re
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlmodel import Session

from app.config import settings
from app.db import SessionLocal
from app.demo_scripts import load_script
from app.models import Consultation, TranscriptSegment
from app.pipeline.drug_matcher import get_drugs, normalize
from app.pipeline.segment_processing import (
    clean_segment_text,
    detect_segment_corrections,
)
from app.schemas import Segment as SegmentRead

router = APIRouter()


async def _send(websocket: WebSocket, payload: dict[str, Any]) -> None:
    await websocket.send_json(payload)


def _medicine_tags(text: str, segment_id: int) -> list[dict[str, Any]]:
    normalized = normalize(text)
    tags: list[dict[str, Any]] = []
    seen: set[str] = set()
    for drug in get_drugs():
        for alias in [drug["brand"], *drug["aliases"]]:
            alias_norm = normalize(alias)
            if alias_norm and re.search(rf"\b{re.escape(alias_norm)}\b", normalized):
                if drug["brand"] not in seen:
                    tags.append(
                        {
                            "kind": "medicine",
                            "value": drug["brand"],
                            "segment_id": segment_id,
                        }
                    )
                    seen.add(drug["brand"])
                break
    return tags


@router.websocket("/consultations/{consultation_id}/transcript")
async def transcript_ws(websocket: WebSocket, consultation_id: int) -> None:
    await websocket.accept()

    with SessionLocal() as session:
        consultation = session.get(Consultation, consultation_id)
        if consultation is None:
            await _send(websocket, {"type": "error", "message": "Consultation not found"})
            await websocket.close(code=1008)
            return
        if consultation.status != "recording":
            await _send(
                websocket,
                {"type": "error", "message": "Consultation is not recording"},
            )
            await websocket.close(code=1008)
            return
        script = load_script(consultation.demo_script_id) if consultation.demo_script_id else None

    if script is None:
        await _send(
            websocket,
            {"type": "error", "message": "No demo script configured for this consultation"},
        )
        await websocket.close(code=1008)
        return

    await _send(websocket, {"type": "status", "status": "recording"})
    cursor_ms = 0

    try:
        for seq, item in enumerate(script.get("segments", []), start=1):
            delay_ms = int(item.get("delay_ms", 1000))
            await asyncio.sleep(delay_ms / 1000)

            raw_text = str(item.get("text", ""))
            language = str(item.get("language", "en"))
            confidence = float(item.get("confidence", 1.0))
            clean_text = clean_segment_text(raw_text, language)
            corrections = detect_segment_corrections(clean_text)
            flagged = confidence < settings.confidence_threshold

            with SessionLocal() as session:
                current = session.get(Consultation, consultation_id)
                if current is None or current.status != "recording":
                    break
                start_ms = int(item.get("start_ms", cursor_ms))
                end_ms = int(item.get("end_ms", start_ms + max(delay_ms, 1)))
                segment = TranscriptSegment(
                    consultation_id=consultation_id,
                    seq=seq,
                    speaker=str(item.get("speaker", "unknown")),
                    raw_text=raw_text,
                    clean_text=clean_text,
                    language=language,
                    confidence=confidence,
                    start_ms=start_ms,
                    end_ms=end_ms,
                    flagged=flagged,
                    flag_reason="low_confidence" if flagged else None,
                    doctor_fixed=False,
                    corrections=corrections,
                )
                session.add(segment)
                session.commit()
                session.refresh(segment)
                payload = SegmentRead.model_validate(segment).model_dump(mode="json")
                segment_id = segment.id
            cursor_ms = end_ms

            tags = _medicine_tags(clean_text, segment_id)
            if corrections:
                tags.append(
                    {
                        "kind": "correction",
                        "value": corrections[-1].get("final"),
                        "segment_id": segment_id,
                    }
                )
            if flagged:
                tags.append(
                    {
                        "kind": "unclear_audio",
                        "value": "low confidence",
                        "segment_id": segment_id,
                    }
                )
            await _send(websocket, {"type": "segment", "segment": payload, "tags": tags})
    except WebSocketDisconnect:
        return
    except Exception as exc:  # C stub/provider failures surface as WS errors
        await _send(websocket, {"type": "error", "message": str(exc)})
        return

    # DECISION: contract shows status "recording"; "ended" is added for the
    # natural end of replay so clients know to stop waiting for segments.
    await _send(websocket, {"type": "status", "status": "ended"})
