"""Order-preserving buffer for offline audio chunk replay (Phase 10).

A's `offlineQueue.ts` retries chunks in `seq` order; this module makes the
server robust even when a later chunk reaches it first. Each transcript is
stored once per `(consultation_id, seq)` and only materialised into segments
once no earlier chunk is missing. Re-uploading a processed chunk is a no-op.
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

from app.models import AudioChunk
from app.pipeline.segment_ingest import next_seq, persist_segments

CHUNK_MS = 5000


def _processed_max(session: Session, consultation_id: int) -> int:
    rows = session.exec(
        select(AudioChunk).where(
            AudioChunk.consultation_id == consultation_id,
            AudioChunk.status == "processed",
        )
    ).all()
    return max((int(row.seq) for row in rows), default=0)


def _flush(session: Session, consultation_id: int) -> list[dict[str, Any]]:
    """Persist every consecutive pending chunk; return WS messages in `seq` order."""
    messages: list[dict[str, Any]] = []
    expected = _processed_max(session, consultation_id) + 1
    while True:
        row = session.exec(
            select(AudioChunk).where(
                AudioChunk.consultation_id == consultation_id,
                AudioChunk.seq == expected,
                AudioChunk.status == "pending",
            )
        ).first()
        if row is None:
            return messages

        items: list[dict[str, Any]] = []
        for index, item in enumerate(row.raw_json):
            item = dict(item)
            start_ms = int(item.get("start_ms", (expected - 1) * CHUNK_MS + index * 1000))
            item.setdefault("start_ms", start_ms)
            item.setdefault("end_ms", start_ms + 1000)
            items.append(item)

        created = persist_segments(
            session,
            consultation_id,
            items,
            seq_start=next_seq(session, consultation_id),
        )
        row.segment_ids = [message["segment"]["id"] for message in created]
        row.status = "processed"
        session.add(row)
        session.commit()
        messages.extend(created)
        expected += 1


def store_chunk(
    session: Session,
    consultation_id: int,
    seq: int,
    mime: str,
    raw_items: list[dict[str, Any]],
) -> tuple[list[int], list[dict[str, Any]]]:
    """Buffer a transcribed chunk and flush all ready chunks.

    Returns the segment ids belonging to `seq` plus every message that should
    be broadcast (including chunks that were waiting behind this one).
    """
    row = session.exec(
        select(AudioChunk).where(
            AudioChunk.consultation_id == consultation_id,
            AudioChunk.seq == seq,
        )
    ).first()
    if row is not None and row.status == "processed":
        # Idempotent retry: the client may not have seen our first response.
        return list(row.segment_ids), []

    if row is None:
        row = AudioChunk(
            consultation_id=consultation_id,
            seq=seq,
            mime=mime,
            raw_json=raw_items,
        )
    else:
        row.raw_json = raw_items
        row.mime = mime
    session.add(row)
    session.commit()

    messages = _flush(session, consultation_id)
    session.refresh(row)
    return list(row.segment_ids), messages
