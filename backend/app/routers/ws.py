"""Live transcript WebSocket with demo-script replay."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlmodel import Session

from app.db import SessionLocal
from app.demo_scripts import load_script
from app.models import Consultation
from app.pipeline.language import update_detected_language
from app.pipeline.segment_ingest import persist_segments
from app.ws_manager import manager

router = APIRouter()


async def _send(websocket: WebSocket, payload: dict[str, Any]) -> None:
    await websocket.send_json(payload)


@router.websocket("/consultations/{consultation_id}/transcript")
async def transcript_ws(websocket: WebSocket, consultation_id: int) -> None:
    await manager.connect(consultation_id, websocket)
    try:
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
            script = (
                load_script(consultation.demo_script_id)
                if consultation.demo_script_id
                else None
            )
            if script is not None:
                # DECISION: demo scripts declare their language; live sessions
                # let STT/paste fill this in instead.
                detected = update_detected_language(
                    consultation.detected_language, [script.get("language")]
                )
                if detected != consultation.detected_language:
                    consultation.detected_language = detected
                    session.add(consultation)
                    session.commit()

        if script is None:
            # DECISION: live consultations have no script; hold the connection
            # open for segments pushed by /audio and /transcript/paste.
            await _send(websocket, {"type": "status", "status": "live"})
            while True:
                try:
                    await websocket.receive_text()
                except WebSocketDisconnect:
                    return

        await _send(websocket, {"type": "status", "status": "recording"})
        cursor_ms = 0
        for seq, item in enumerate(script.get("segments", []), start=1):
            delay_ms = int(item.get("delay_ms", 1000))
            await asyncio.sleep(delay_ms / 1000)

            start_ms = int(item.get("start_ms", cursor_ms))
            end_ms = int(item.get("end_ms", start_ms + max(delay_ms, 1)))
            with SessionLocal() as session:
                current = session.get(Consultation, consultation_id)
                if current is None or current.status != "recording":
                    break
                messages = persist_segments(
                    session,
                    consultation_id,
                    [
                        {
                            "speaker": item.get("speaker", "unknown"),
                            "text": str(item.get("text", "")),
                            "language": str(item.get("language", "en")),
                            "confidence": float(item.get("confidence", 1.0)),
                            "start_ms": start_ms,
                            "end_ms": end_ms,
                        }
                    ],
                    seq_start=seq,
                )
            cursor_ms = end_ms
            await manager.broadcast(consultation_id, messages[0])
    except WebSocketDisconnect:
        return
    except Exception as exc:  # C stub/provider failures surface as WS errors
        await _send(websocket, {"type": "error", "message": str(exc)})
        return
    finally:
        manager.disconnect(consultation_id, websocket)

    # DECISION: contract shows status "recording"; "ended" is added for the
    # natural end of replay so clients know to stop waiting for segments.
    await _send(websocket, {"type": "status", "status": "ended"})
