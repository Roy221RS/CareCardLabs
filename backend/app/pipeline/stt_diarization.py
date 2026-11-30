"""Apply Sarvam batch diarization roles after a consultation ends (Member C).

Live REST chunks have no speaker labels. This module re-transcribes the merged
WAV recording with ``with_diarization=True`` and rebuilds the transcript into
doctor/patient turns. It runs when the caller opts in
(``POST /consultations/{id}/end?diarize=true``) or when
``SARVAM_DIARIZE_ON_END=1`` is set, because batch transcription spends API
credits. Doctor-fixed segments are never overwritten.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from types import SimpleNamespace
from typing import Any

from sqlmodel import Session, select

from app.config import settings
from app.models import AudioChunk, TranscriptSegment
from app.pipeline.segment_processing import clean_segment_text, detect_segment_corrections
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


def _time_score(item: STTSegment, segment: Any) -> float:
    if item.end_ms <= 0 or segment.end_ms <= 0:
        return 0.0
    overlap = max(0, min(item.end_ms, segment.end_ms) - max(item.start_ms, segment.start_ms))
    union = max(item.end_ms, segment.end_ms) - min(item.start_ms, segment.start_ms)
    return overlap / union if union else 0.0


def _best_segment(
    item: STTSegment,
    segments: list[TranscriptSegment],
    *,
    text_snapshot: dict[int, str] | None = None,
    time_snapshot: dict[int, tuple[int, int]] | None = None,
) -> TranscriptSegment | None:
    """Find the live segment a diarized turn came from, ignoring doctor edits.

    Snapshots matter when one live segment is split: the first turn rewrites
    that row, but later turns must still be matched against the original merged
    text and time range.
    """
    best: TranscriptSegment | None = None
    best_score = 0.0
    for segment in segments:
        if segment.doctor_fixed or segment.id is None:
            continue
        key = int(segment.id)
        text = (text_snapshot or {}).get(key, segment.clean_text or segment.raw_text)
        score = _text_score(item.text, text)
        start, end = (time_snapshot or {}).get(key, (int(segment.start_ms or 0), int(segment.end_ms or 0)))
        score += 0.25 * _time_score(item, SimpleNamespace(start_ms=start, end_ms=end))
        if score > best_score:
            best, best_score = segment, score
    return best if best_score >= 0.15 else None


def _confidence_threshold() -> float:
    return float(getattr(settings, "confidence_threshold", 0.75))


def _apply_item(
    item: STTSegment, segment: TranscriptSegment, language_hint: str
) -> None:
    """Replace a live/unknown row with a diarized turn, preserving clinical text."""
    language = str(item.language or language_hint or "mixed")
    clean_text = clean_segment_text(item.text, language)
    confidence = float(item.confidence)
    flagged = confidence < _confidence_threshold()
    segment.speaker = item.speaker
    segment.raw_text = item.text
    segment.clean_text = clean_text
    segment.language = language
    segment.confidence = confidence
    segment.start_ms = int(item.start_ms)
    segment.end_ms = max(int(item.end_ms), int(item.start_ms) + 1)
    segment.flagged = flagged
    segment.flag_reason = "low_confidence" if flagged else None
    segment.corrections = detect_segment_corrections(clean_text)
    segment.doctor_fixed = False


def _clone_segment(
    session: Session,
    source: TranscriptSegment,
    consultation_id: int,
    seq: int,
) -> TranscriptSegment:
    row = TranscriptSegment(
        consultation_id=consultation_id,
        seq=seq,
        speaker=source.speaker,
        raw_text=source.raw_text,
        clean_text=source.clean_text,
        language=source.language,
        confidence=source.confidence,
        start_ms=source.start_ms,
        end_ms=source.end_ms,
        flagged=source.flagged,
        flag_reason=source.flag_reason,
        doctor_fixed=source.doctor_fixed,
        corrections=list(source.corrections or []),
    )
    session.add(row)
    session.flush()
    session.refresh(row)
    return row


def apply_diarized_roles(
    session: Session,
    consultation_id: int,
    *,
    diarize: bool = False,
    doctor_speaker: str | None = None,
    provider: Any | None = None,
) -> dict[str, Any]:
    """Rebuild stored segments from a full-file Sarvam diarization result.

    A live 5-second chunk can contain both voices. The REST response returns
    one unknown-speaker segment for that turn; diarization may return two or
    more entries. When several entries map to the same live segment, the first
    updates it and the rest become new ordered segments, so SOAP extraction
    sees real doctor/patient turns instead of one merged block.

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

        fixed = [row for row in segments if row.doctor_fixed]
        text_snapshot = {
            int(row.id): row.clean_text or row.raw_text
            for row in segments
            if row.id is not None
        }
        time_snapshot = {
            int(row.id): (int(row.start_ms or 0), int(row.end_ms or 0))
            for row in segments
            if row.id is not None
        }
        used: set[int] = set()
        relabelled = 0
        split = 0
        inserted = 0
        removed = 0
        next_seq = max((int(row.seq) for row in segments), default=0) + 1

        for item in items:
            segment = _best_segment(
                item,
                list(segments),
                text_snapshot=text_snapshot,
                time_snapshot=time_snapshot,
            )
            if segment is None or segment.id is None:
                if any(_text_score(item.text, row.clean_text or row.raw_text) >= 0.5 for row in fixed):
                    continue  # already preserved as a doctor-corrected row
                template = segments[0]
                clone = _clone_segment(session, template, consultation_id, next_seq)
                next_seq += 1
                if clone.id is not None and template.id is not None:
                    text_snapshot[int(clone.id)] = text_snapshot.get(
                        int(template.id), template.clean_text or template.raw_text
                    )
                    time_snapshot[int(clone.id)] = time_snapshot.get(
                        int(template.id), (int(template.start_ms or 0), int(template.end_ms or 0))
                    )
                segment = clone
                segments.append(clone)
                inserted += 1
            elif segment.id in used:
                # A second diarized turn came from the same merged live chunk.
                template = segment
                clone = _clone_segment(session, template, consultation_id, next_seq)
                next_seq += 1
                if clone.id is not None and template.id is not None:
                    text_snapshot[int(clone.id)] = text_snapshot.get(
                        int(template.id), template.clean_text or template.raw_text
                    )
                    time_snapshot[int(clone.id)] = time_snapshot.get(
                        int(template.id), (int(template.start_ms or 0), int(template.end_ms or 0))
                    )
                segments.append(clone)
                segment = clone
                split += 1

            _apply_item(item, segment, hint)
            used.add(int(segment.id))
            relabelled += 1

        # Live REST chunks often overlap the batch transcript with slightly
        # different wording. Drop those unused duplicates so the review page
        # does not show the same turn twice (with stale 0ms timestamps).
        redundant: list[TranscriptSegment] = []
        for row in segments:
            if row.doctor_fixed or row.id is None or int(row.id) in used:
                continue
            row_text = row.clean_text or row.raw_text
            if any(_text_score(row_text, item.text) >= 0.25 for item in items):
                redundant.append(row)
        removed_ids: set[int] = set()
        for row in redundant:
            if row.id is not None:
                removed_ids.add(int(row.id))
            session.delete(row)
            segments.remove(row)
            removed += 1
        if removed_ids:
            for chunk in session.exec(
                select(AudioChunk).where(AudioChunk.consultation_id == consultation_id)
            ).all():
                if chunk.segment_ids:
                    chunk.segment_ids = [
                        int(value) for value in chunk.segment_ids if int(value) not in removed_ids
                    ]
                    session.add(chunk)

        # Rebuild chronological order so split turns sit beside their neighbours.
        for index, row in enumerate(
            sorted(segments, key=lambda row: (int(row.start_ms or 0), int(row.seq or 0))), 1
        ):
            row.seq = index
            session.add(row)
        session.commit()

        return {
            "status": "ok",
            "relabelled": relabelled,
            "split": split,
            "inserted": inserted,
            "removed_duplicates": removed,
            "entries": len(items),
            "doctor_speaker": getattr(batch, "last_doctor_speaker", ""),
            "job_id": getattr(batch, "last_job_id", ""),
        }
    except Exception as exc:
        logger.warning("Sarvam diarization skipped for %s: %s", consultation_id, exc)
        return {"status": "error", "reason": str(exc)[:300]}
