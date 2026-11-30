"""Consultation lifecycle and transcript segment edits."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlmodel import Session

from app.db import get_session
from app.demo_scripts import load_script
from app.models import Consultation as ConsultationRow
from app.models import Patient as PatientRow
from app.models import TranscriptSegment, utcnow
from app.pipeline.audio_queue import store_chunk
from app.pipeline.language import update_detected_language
from app.pipeline.segment_ingest import as_items, next_seq, persist_segments
from app.provider_bridge import get_stt, stt_is_configured
from app.schemas import (
    Consultation as ConsultationRead,
)
from app.schemas import (
    ConsultationCreate,
    Segment as SegmentRead,
    SegmentPatch,
    TranscriptPaste,
)
from app.ws_manager import manager

router = APIRouter()
segments_router = APIRouter()

_SPEAKERS = {"doctor", "patient", "unknown"}
_PASTE_SPEAKER = re.compile(
    r"^\s*(doctor|patient|d|p)\s*:\s*(.*?)\s*$", re.IGNORECASE
)


def _recording_consultation(
    session: Session, consultation_id: int
) -> ConsultationRow:
    consultation = session.get(ConsultationRow, consultation_id)
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found")
    if consultation.status != "recording":
        raise HTTPException(status_code=409, detail="Consultation is not recording")
    return consultation


@router.post("/consultations", response_model=ConsultationRead, status_code=201)
def create_consultation(
    payload: ConsultationCreate, session: Session = Depends(get_session)
) -> ConsultationRow:
    if session.get(PatientRow, payload.patient_id) is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    if payload.demo_script_id and load_script(payload.demo_script_id) is None:
        raise HTTPException(status_code=404, detail="Demo script not found")
    consultation = ConsultationRow(
        patient_id=payload.patient_id,
        demo_script_id=payload.demo_script_id,
        status="consent_pending",
    )
    session.add(consultation)
    session.commit()
    session.refresh(consultation)
    return consultation


@router.post("/consultations/{consultation_id}/consent", response_model=ConsultationRead)
def give_consent(
    consultation_id: int, session: Session = Depends(get_session)
) -> ConsultationRow:
    consultation = session.get(ConsultationRow, consultation_id)
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found")
    if consultation.status != "consent_pending":
        raise HTTPException(status_code=409, detail="Consent already recorded")
    consultation.consent_given_at = utcnow()
    consultation.started_at = consultation.consent_given_at
    consultation.status = "recording"
    session.add(consultation)
    session.commit()
    session.refresh(consultation)
    return consultation


@router.post("/consultations/{consultation_id}/end", response_model=ConsultationRead)
def end_consultation(
    consultation_id: int,
    diarize: bool = False,
    doctor_speaker: str | None = None,
    session: Session = Depends(get_session),
) -> ConsultationRow:
    consultation = session.get(ConsultationRow, consultation_id)
    if consultation is None:
        raise HTTPException(status_code=404, detail="Consultation not found")
    if consultation.status != "recording":
        raise HTTPException(status_code=409, detail="Consultation is not recording")
    consultation.ended_at = utcnow()
    consultation.status = "ended"
    session.add(consultation)
    session.commit()
    session.refresh(consultation)

    # Member C: opt-in full-file diarization relabels live STT segments.
    from app.pipeline.stt_diarization import apply_diarized_roles, diarization_requested

    if diarization_requested(diarize):
        apply_diarized_roles(
            session, consultation_id, diarize=True, doctor_speaker=doctor_speaker
        )
    return consultation


_NO_STT = "No speech provider configured — use demo mode or paste transcript"


def _clean_audio_mime(mime: str | None) -> str:
    """Strip codec parameters; Sarvam rejects `audio/webm;codecs=opus`."""
    return (mime or "audio/webm").split(";", 1)[0].strip().lower() or "audio/webm"


@router.post("/consultations/{consultation_id}/audio", response_model=list[SegmentRead])
async def upload_audio_chunk(
    consultation_id: int,
    seq: int = Form(..., ge=1),
    audio: UploadFile = File(...),
    mime: str | None = Form(None),
    session: Session = Depends(get_session),
) -> list[dict[str, Any]]:
    """Phase 7: chunk → STT → cleanup/tags → ordered live transcript.

    Phase 10: out-of-order chunks are buffered by `seq` and flushed in order;
    a retried chunk returns the same segment rows instead of duplicating them.
    """
    consultation = _recording_consultation(session, consultation_id)
    if not stt_is_configured():
        raise HTTPException(status_code=503, detail=_NO_STT)
    try:
        provider = get_stt()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=_NO_STT) from exc

    content_type = _clean_audio_mime(mime or audio.content_type)
    audio_bytes = await audio.read()
    # Member C: keep the raw bytes for post-consultation batch diarization.
    from app.pipeline.stt_audio_store import store_audio_chunk_bytes

    store_audio_chunk_bytes(consultation_id, seq, audio_bytes, content_type)
    try:
        raw = await provider.transcribe_chunk(
            audio_bytes, content_type, consultation.detected_language
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Speech provider failed: {exc}") from exc

    items = as_items(raw or [])
    detected = update_detected_language(
        consultation.detected_language, [item.get("language") for item in items]
    )
    if detected != consultation.detected_language:
        consultation.detected_language = detected
        session.add(consultation)
        session.commit()

    segment_ids, messages = store_chunk(
        session, consultation_id, seq, content_type, items
    )
    for message in messages:
        await manager.broadcast(consultation_id, message)
    return [
        SegmentRead.model_validate(session.get(TranscriptSegment, segment_id)).model_dump(
            mode="json"
        )
        for segment_id in segment_ids
    ]


def _parse_pasted_text(text: str, language: str) -> list[dict[str, Any]]:
    """Split dictation-pane text into segments; Doctor:/Patient: set speaker."""
    items: list[dict[str, Any]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        match = _PASTE_SPEAKER.match(line)
        if match:
            token = match.group(1).lower()
            speaker = "doctor" if token in {"doctor", "d"} else "patient"
            content = match.group(2).strip()
        else:
            speaker, content = "unknown", line
        if not content:
            continue
        # DECISION: typed/dictated text is doctor-supplied, so it is fixed and
        # eligible for extraction at confidence 1.0.
        items.append(
            {
                "speaker": speaker,
                "text": content,
                "language": language,
                "confidence": 1.0,
                "doctor_fixed": True,
            }
        )
    return items


@router.post(
    "/consultations/{consultation_id}/transcript/paste",
    response_model=list[SegmentRead],
)
async def paste_transcript(
    consultation_id: int,
    payload: TranscriptPaste,
    session: Session = Depends(get_session),
) -> list[dict[str, Any]]:
    """Phase 7: Wispr Flow / typed transcript fallback."""
    consultation = _recording_consultation(session, consultation_id)
    items = _parse_pasted_text(
        payload.text, consultation.detected_language or "mixed"
    )
    if not items:
        raise HTTPException(status_code=422, detail="No transcript lines found")

    detected = update_detected_language(
        consultation.detected_language, [item["language"] for item in items]
    )
    if detected != consultation.detected_language:
        consultation.detected_language = detected
        session.add(consultation)
        session.commit()

    messages = persist_segments(
        session, consultation_id, items, seq_start=next_seq(session, consultation_id)
    )
    for message in messages:
        await manager.broadcast(consultation_id, message)
    return [message["segment"] for message in messages]


@segments_router.patch("/{segment_id}", response_model=SegmentRead)
def patch_segment(
    segment_id: int, payload: SegmentPatch, session: Session = Depends(get_session)
) -> TranscriptSegment:
    segment = session.get(TranscriptSegment, segment_id)
    if segment is None:
        raise HTTPException(status_code=404, detail="Segment not found")
    if payload.speaker is not None:
        if payload.speaker not in _SPEAKERS:
            raise HTTPException(status_code=422, detail="Unknown speaker")
        segment.speaker = payload.speaker
        segment.doctor_fixed = True
    if payload.text is not None:
        # DECISION: an edited segment becomes the doctor's own source text.
        segment.raw_text = payload.text
        segment.clean_text = payload.text
        segment.doctor_fixed = True
    if payload.doctor_fixed is not None:
        segment.doctor_fixed = payload.doctor_fixed
    session.add(segment)
    session.commit()
    session.refresh(segment)
    return segment
