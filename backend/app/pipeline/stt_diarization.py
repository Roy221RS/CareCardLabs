"""Apply Sarvam batch diarization roles after a consultation ends (Member C).

Only runs when the caller opts in (``POST /consultations/{id}/end?diarize=true``)
or ``SARVAM_DIARIZE_ON_END=1`` is set, because batch transcription spends API
credits. Existing doctor-fixed segments are never overwritten.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import Any

from sqlmodel import Session, select

from app.config import settings
from app.models import TranscriptSegment
from app.pipeline.stt_audio_store import build_full_audio
from app.providers.models import STTSegment
from app.providers.stt_sarvam import SarvamBatchSTT

logger = logging.getLogger(__name__)

_ENABLED_VALUES = {"1", "true", "yes", "on"}
_TOKEN = re.compile(r"\w+", re.UNICODE)


def diarization_requested(force: bool = False) -> bool:
    return force or os.getenv("SARVAM_DIARIZE_ON_END", "").strip().lower() in _ENABLED_VALUES


def _tokens(text: str) -> set[str]:
    return set(_TOKEN.findall((text or "").lower()))


def _text_score(left: str, right: str) -> float:
    a, b = _tokens(left), _tokens(right)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _time_score(item: STTSegment, segment: TranscriptSegment) -> float:
    if item.end_ms <= 0 or segment.end_ms <= 0:
        return 0.0
    overlap = max(0, min(item.end_ms, segment.end_ms) - max(item.start_ms, segment.start_ms))
    union = max(item.end_ms, segment.end_ms) - min(item.start_ms, segment.start_ms)
    return overlap / union if union else 0.0


def _best_segment(
    item: STTSegment, segments: list[TranscriptSegment], used: set[int]
) -> TranscriptSegment | None:
    best: TranscriptSegment | None = None
    best_score = 0.0
    for segment in segments:
        if segment.doctor_fixed or segment.id in used:
            continue
        score = _text_score(item.text, segment.clean_text or segment.raw_text)
        score += 0.25 * _time_score(item, segment)
        if score > best_score:
            best, best_score = segment, score
    return best if best_score >= 0.15 else None


def apply_diarized_roles(
    session: Session,
    consultation_id: int,
    *,
    diarize: bool = False,
    doctor_speaker: str | None = None,
    provider: Any | None = None,
) -> dict[str, Any]:
    """Relabel stored segments from a full-file Sarvam diarization result.

    Returns a JSON-friendly summary; errors are logged and returned instead of
    failing the End Consultation request.
    """
    if not diarization_requested(diarize):
        return {"status": "skipped", "reason": "not_requested"}
    if not settings.sarvam_api_key:
        return {"status": "skipped", "reason": "no_api_key"}

    try:
        segments = session.exec(
            select(TranscriptSegment)
            .where(TranscriptSegment.consultation_id == consultation_id)
            .order_by(TranscriptSegment.seq)
        ).all()
        if not segments:
            return {"status": "skipped", "reason": "no_segments"}

        audio, mime, filename = build_full_audio(consultation_id)
        batch = provider or SarvamBatchSTT()
        hint = str(getattr(segments[0], "language", "") or "mixed")
        items: list[STTSegment] = asyncio.run(
            batch.transcribe_file(audio, filename, mime, hint, doctor_speaker or "auto")
        )
        if not items:
            return {"status": "skipped", "reason": "empty_transcript"}

        used: set[int] = set()
        relabelled = 0
        for item in items:
            segment = _best_segment(item, list(segments), used)
            if segment is None or segment.id is None:
                continue
            segment.speaker = item.speaker
            session.add(segment)
            used.add(segment.id)
            relabelled += 1
        session.commit()
        return {
            "status": "ok",
            "relabelled": relabelled,
            "entries": len(items),
            "doctor_speaker": getattr(batch, "last_doctor_speaker", ""),
            "job_id": getattr(batch, "last_job_id", ""),
        }
    except Exception as exc:
        logger.warning("Sarvam diarization skipped for %s: %s", consultation_id, exc)
        return {"status": "error", "reason": str(exc)[:300]}
