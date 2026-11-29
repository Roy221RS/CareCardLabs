"""Member C — local audio buffer for batch diarization."""

from __future__ import annotations

import io
import wave
from pathlib import Path

import pytest

from app.pipeline import stt_audio_store


def _wav(frames: bytes) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(frames)
    return output.getvalue()


def test_single_chunk_is_passed_through(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(stt_audio_store, "_AUDIO_ROOT", tmp_path)
    assert stt_audio_store.store_audio_chunk_bytes(7, 1, b"OPUS", "audio/webm") is not None
    audio, mime, filename = stt_audio_store.build_full_audio(7)
    assert (audio, mime, filename) == (b"OPUS", "audio/webm", "consultation-7.webm")


def test_wav_chunks_are_merged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(stt_audio_store, "_AUDIO_ROOT", tmp_path)
    stt_audio_store.store_audio_chunk_bytes(8, 1, _wav(b"\x01\x00" * 10), "audio/wav")
    stt_audio_store.store_audio_chunk_bytes(8, 2, _wav(b"\x02\x00" * 10), "audio/wav")
    audio, mime, filename = stt_audio_store.build_full_audio(8)
    assert mime == "audio/wav"
    assert filename == "consultation-8.wav"
    with wave.open(io.BytesIO(audio), "rb") as handle:
        assert handle.getframerate() == 16000
        assert handle.readframes(handle.getnframes()) == b"\x01\x00" * 10 + b"\x02\x00" * 10


def test_multiple_compressed_chunks_are_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(stt_audio_store, "_AUDIO_ROOT", tmp_path)
    stt_audio_store.store_audio_chunk_bytes(9, 1, b"OPUS1", "audio/webm")
    stt_audio_store.store_audio_chunk_bytes(9, 2, b"OPUS2", "audio/webm")
    with pytest.raises(RuntimeError, match="cannot be merged safely"):
        stt_audio_store.build_full_audio(9)
