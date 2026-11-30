"""SQLModel tables (plan .md section 6.3)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Column, JSON, UniqueConstraint
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    # SQLModel's UTCDateTime requires timezone-aware values on bind.
    return datetime.now(timezone.utc)


class Patient(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    # Clinical facts are only present when a real record supplies them. The
    # demo placeholder leaves every one null/empty ("Not stated").
    age_years: int | None = None
    weight_kg: float | None = None
    sex: str | None = None
    phone: str | None = None
    preferred_language: str = "en"
    allergies: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, default=list)
    )
    active_medicines: list[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, default=list)
    )
    is_synthetic: bool = True
    # Legacy seeded records stay addressable for old consultations but are
    # hidden from the pick list. Patient-entered records set this to False.
    is_demo: bool = True


class Consultation(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    patient_id: int = Field(foreign_key="patient.id", index=True)
    status: str = "consent_pending"
    care_card_language: str | None = None
    detected_language: str | None = None
    consent_given_at: datetime | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    approved_at: datetime | None = None
    demo_script_id: str | None = None


class TranscriptSegment(SQLModel, table=True):
    __tablename__ = "transcript_segment"

    id: int | None = Field(default=None, primary_key=True)
    consultation_id: int = Field(foreign_key="consultation.id", index=True)
    seq: int
    speaker: str
    raw_text: str
    clean_text: str
    language: str
    confidence: float
    start_ms: int
    end_ms: int
    flagged: bool = False
    flag_reason: str | None = None
    doctor_fixed: bool = False
    corrections: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, default=list)
    )


class AudioChunk(SQLModel, table=True):
    """Phase 10: buffered audio chunks so IndexedDB retries keep `seq` order.

    A's offline queue uploads chunks in order on reconnect, but a network
    hiccup can still deliver a later chunk first. STT results are stored here
    until every earlier chunk has arrived, then flushed as ordered segments.
    """

    __tablename__ = "audio_chunk"
    __table_args__ = (
        UniqueConstraint("consultation_id", "seq", name="uq_audio_chunk_consultation_seq"),
    )

    id: int | None = Field(default=None, primary_key=True)
    consultation_id: int = Field(foreign_key="consultation.id", index=True)
    seq: int
    mime: str = "audio/webm"
    raw_json: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, default=list)
    )
    status: str = "pending"  # "pending" | "processed"
    segment_ids: list[int] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, default=list)
    )


class Note(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    consultation_id: int = Field(foreign_key="consultation.id", index=True)
    soap_json: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    status: str = "draft"
    version: int = 1
    updated_at: datetime = Field(default_factory=utcnow)


class CareCard(SQLModel, table=True):
    __tablename__ = "care_card"

    id: int | None = Field(default=None, primary_key=True)
    consultation_id: int = Field(foreign_key="consultation.id", index=True)
    language: str
    content_json: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    audio_path: str | None = None
    status: str = "draft"
    # DECISION: version is needed by Phase 8 audio cache invalidation; keep it
    # in the table from day one rather than changing the schema later.
    version: int = 1


class SafetyFlag(SQLModel, table=True):
    __tablename__ = "safety_flag"

    id: int | None = Field(default=None, primary_key=True)
    consultation_id: int = Field(foreign_key="consultation.id", index=True)
    type: str
    severity: str  # "block" | "warn"
    message: str
    related_item_id: str | None = None
    status: str = "open"  # "open" | "resolved" | "acknowledged"
    resolution_note: str | None = None


class AuditLog(SQLModel, table=True):
    __tablename__ = "audit_log"

    id: int | None = Field(default=None, primary_key=True)
    consultation_id: int = Field(foreign_key="consultation.id", index=True)
    actor: str
    action: str
    field_path: str | None = None
    before: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    after: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    timestamp: datetime = Field(default_factory=utcnow)
