"""Member C — STT CLI smoke tests (no network)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.providers import stt_cli
from app.providers.base import STTSegment


def _settings(key: str = "test-key") -> SimpleNamespace:
    return SimpleNamespace(sarvam_api_key=key)


def _audio(tmp_path: Path) -> Path:
    path = tmp_path / "hinglish.wav"
    path.write_bytes(b"RIFF-fake-wav")
    return path


def _summary(capsys: pytest.CaptureFixture[str]) -> dict[str, Any]:
    return json.loads(capsys.readouterr().out)


def test_dry_run_never_calls_a_provider(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setattr(stt_cli, "settings", _settings())

    def forbidden(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("provider must not be created in dry-run mode")

    monkeypatch.setattr(stt_cli, "SarvamSTT", forbidden)
    monkeypatch.setattr(stt_cli, "SarvamBatchSTT", forbidden)
    path = _audio(tmp_path)
    out = tmp_path / "result.json"
    assert (
        stt_cli.main(["--audio", str(path), "--dry-run", "--language", "mixed", "--out", str(out)])
        == 0
    )
    summary = _summary(capsys)
    assert summary["mode"] == "batch-diarized"
    assert summary["language_code"] == "auto"
    assert summary["key_configured"] is True
    assert summary["segments"] == []
    assert json.loads(out.read_text(encoding="utf-8")) == summary


class _FakeRest:
    def __init__(self, mode: str) -> None:
        self.mode = mode

    async def transcribe_chunk(self, audio: bytes, mime: str, hint: str | None):
        assert audio == b"RIFF-fake-wav"
        return [
            STTSegment(
                speaker="unknown",
                text="Dolo 650 after food",
                language="mixed",
                confidence=0.9,
                start_ms=0,
                end_ms=5000,
            )
        ]


def test_rest_mode_returns_unknown_speakers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setattr(stt_cli, "settings", _settings())
    monkeypatch.setattr(stt_cli, "SarvamSTT", _FakeRest)
    assert stt_cli.main(["--audio", str(_audio(tmp_path)), "--rest", "--language", "hi"]) == 0
    summary = _summary(capsys)
    assert summary["mode"] == "rest"
    assert summary["segment_count"] == 1
    assert summary["segments"][0]["speaker"] == "unknown"
    assert summary["language_code"] == "hi-IN"


class _FakeBatch:
    def __init__(self, **kwargs: Any) -> None:
        self.last_job_id = "job-42"
        self.last_doctor_speaker = "1"

    async def transcribe_file(self, audio, filename, mime, hint, doctor_speaker):
        assert filename.endswith(".wav")
        return [
            STTSegment(
                speaker="patient",
                text="Hello doctor",
                language="mixed",
                confidence=0.9,
                start_ms=0,
                end_ms=2000,
            ),
            STTSegment(
                speaker="doctor",
                text="Dolo 650",
                language="mixed",
                confidence=0.9,
                start_ms=2000,
                end_ms=4000,
            ),
        ]


def test_batch_mode_prints_labeled_segments(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setattr(stt_cli, "settings", _settings())
    monkeypatch.setattr(stt_cli, "SarvamBatchSTT", _FakeBatch)
    path = _audio(tmp_path)
    assert stt_cli.main(["--audio", str(path), "--doctor-speaker", "auto"]) == 0
    summary = _summary(capsys)
    assert summary["job_id"] == "job-42"
    assert summary["doctor_speaker_resolved"] == "1"
    assert [item["speaker"] for item in summary["segments"]] == ["patient", "doctor"]


def test_offline_relabel_fixes_single_patient_voice_without_api_call(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setattr(stt_cli, "settings", _settings())
    monkeypatch.setattr(stt_cli, "SarvamBatchSTT", lambda **kwargs: pytest.fail("no provider"))
    source = tmp_path / "wrong.json"
    source.write_text(
        json.dumps(
            {
                "segments": [
                    {
                        "speaker": "doctor",
                        "text": "Hello Doctor, ನನಗೆ ಸ್ವಲ್ಪ cold ಆಗಿದೆ",
                        "language": "mixed",
                        "confidence": 0.999,
                        "start_ms": 770,
                        "end_ms": 6610,
                    },
                    {
                        "speaker": "doctor",
                        "text": "I don't know what the issue is",
                        "language": "mixed",
                        "confidence": 0.999,
                        "start_ms": 7670,
                        "end_ms": 13230,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "fixed.json"
    assert stt_cli.main(["--from-json", str(source), "--out", str(out)]) == 0
    summary = _summary(capsys)
    assert summary["mode"] == "offline-relabel"
    assert summary["doctor_speaker_resolved"] == "none"
    assert [item["speaker"] for item in summary["segments"]] == ["patient", "patient"]
    assert [item["speaker"] for item in json.loads(out.read_text(encoding="utf-8"))["segments"]] == [
        "patient",
        "patient",
    ]


def test_missing_audio_exits_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setattr(stt_cli, "settings", _settings())
    assert stt_cli.main(["--audio", str(tmp_path / "missing.wav")]) == 2
    assert "audio file not found" in capsys.readouterr().err
