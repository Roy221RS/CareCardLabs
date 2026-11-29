"""Member C — apply diarized roles without overwriting doctor edits."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from sqlmodel import Session, SQLModel, create_engine, select
from sqlmodel.pool import StaticPool

from app import models  # noqa: F401 — register tables
from app.pipeline import stt_diarization
from app.providers.base import STTSegment


class _FakeBatch:
    def __init__(self) -> None:
        self.last_job_id = "job-1"
        self.last_doctor_speaker = "1"

    async def transcribe_file(self, audio, filename, mime, hint, doctor_speaker):
        assert audio == b"audio"
        return [
            STTSegment(
                speaker="patient",
                text="Hello doctor kal raat 101 tha",
                language="mixed",
                confidence=0.9,
                start_ms=0,
                end_ms=4000,
            ),
            STTSegment(
                speaker="doctor",
                text="Dolo 650 after food",
                language="mixed",
                confidence=0.9,
                start_ms=4000,
                end_ms=8000,
            ),
        ]


def _session() -> Session:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    return Session(engine, expire_on_commit=False)


def test_diarization_is_opt_in() -> None:
    assert not stt_diarization.diarization_requested(False)
    assert stt_diarization.diarization_requested(True)


def test_apply_diarized_roles_relabels_only_editable_segments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        stt_diarization, "settings", SimpleNamespace(sarvam_api_key="test-key")
    )
    monkeypatch.setattr(
        stt_diarization,
        "build_full_audio",
        lambda consultation_id: (b"audio", "audio/wav", "consultation.wav"),
    )
    with _session() as session:
        session.add_all(
            [
                models.TranscriptSegment(
                    consultation_id=1,
                    seq=1,
                    speaker="unknown",
                    raw_text="Hello doctor kal raat 101 tha",
                    clean_text="Hello doctor kal raat 101 tha",
                    language="mixed",
                    confidence=0.9,
                    start_ms=0,
                    end_ms=4000,
                ),
                models.TranscriptSegment(
                    consultation_id=1,
                    seq=2,
                    speaker="unknown",
                    raw_text="Dolo 650 after food",
                    clean_text="Dolo 650 after food",
                    language="mixed",
                    confidence=0.9,
                    start_ms=4000,
                    end_ms=8000,
                ),
                models.TranscriptSegment(
                    consultation_id=1,
                    seq=3,
                    speaker="doctor",
                    raw_text="Dolo 650 after food",
                    clean_text="Dolo 650 after food",
                    language="mixed",
                    confidence=1.0,
                    start_ms=8000,
                    end_ms=12000,
                    doctor_fixed=True,
                ),
            ]
        )
        session.commit()

        summary: dict[str, Any] = stt_diarization.apply_diarized_roles(
            session, 1, diarize=True, provider=_FakeBatch()
        )
        assert summary["status"] == "ok"
        assert summary["relabelled"] == 2
        assert summary["doctor_speaker"] == "1"

        rows = session.exec(select(models.TranscriptSegment)).all()
        assert [row.speaker for row in rows] == ["patient", "doctor", "doctor"]


def test_apply_diarized_roles_skips_when_not_requested() -> None:
    with _session() as session:
        assert stt_diarization.apply_diarized_roles(session, 1)["reason"] == "not_requested"
