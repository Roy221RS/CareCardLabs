"""Local audio buffer for Sarvam batch diarization (Member C).

Member B's chunk endpoint already persists transcribed JSON; this module keeps
the raw uploaded bytes alongside it so ``apply_diarized_roles`` can rebuild a
whole consultation after "End". Files live in the gitignored
``backend/data/audio/`` directory — never in a commit.
"""

from __future__ import annotations

import io
import json
import logging
import wave
from pathlib import Path

logger = logging.getLogger(__name__)

_AUDIO_ROOT = Path(__file__).resolve().parents[2] / "data" / "audio"
_WAV_MIMES = {"audio/wav", "audio/x-wav", "audio/wave"}
_EXTENSIONS = {
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/opus": "opus",
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/aac": "aac",
    "audio/flac": "flac",
    "audio/x-flac": "flac",
}


def consultation_dir(consultation_id: int) -> Path:
    return _AUDIO_ROOT / str(int(consultation_id))


def store_audio_chunk_bytes(
    consultation_id: int, seq: int, audio: bytes, mime: str
) -> Path | None:
    """Best-effort raw chunk storage; a disk failure must not break live STT."""
    try:
        directory = consultation_dir(consultation_id)
        directory.mkdir(parents=True, exist_ok=True)
        clean_mime = (mime or "audio/webm").split(";")[0].strip()
        path = directory / f"chunk-{int(seq):06d}.{_EXTENSIONS.get(clean_mime, 'bin')}"
        path.write_bytes(audio)
        path.with_suffix(".json").write_text(
            json.dumps({"seq": int(seq), "mime": clean_mime}), encoding="utf-8"
        )
        return path
    except OSError as exc:
        logger.warning("Could not store audio chunk %s/%s: %s", consultation_id, seq, exc)
        return None


def load_audio_chunks(consultation_id: int) -> list[tuple[bytes, str]]:
    directory = consultation_dir(consultation_id)
    if not directory.is_dir():
        return []
    chunks: list[tuple[bytes, str]] = []
    for path in sorted(directory.glob("chunk-*.*")):
        if path.suffix == ".json":
            continue
        metadata_path = path.with_suffix(".json")
        mime = "audio/webm"
        if metadata_path.is_file():
            try:
                mime = json.loads(metadata_path.read_text(encoding="utf-8")).get("mime") or mime
            except (OSError, ValueError):
                pass
        chunks.append((path.read_bytes(), mime))
    return chunks


def build_full_audio(consultation_id: int) -> tuple[bytes, str, str]:
    """Return (audio, mime, filename) for the whole consultation.

    One chunk is passed through unchanged. Multiple WAV chunks are merged with
    the stdlib ``wave`` module. Multiple compressed chunks (e.g. separate
    WebM/Opus files) are refused rather than concatenated into a corrupt file;
    use the CLI with one full clip for that case.
    """
    chunks = load_audio_chunks(consultation_id)
    if not chunks:
        raise RuntimeError("No stored audio chunks for this consultation")
    if len(chunks) == 1:
        audio, mime = chunks[0]
        extension = _EXTENSIONS.get(mime.split(";")[0].strip(), "bin")
        return audio, mime, f"consultation-{consultation_id}.{extension}"

    if not all(mime.split(";")[0].strip() in _WAV_MIMES for _audio, mime in chunks):
        raise RuntimeError(
            "Multiple non-WAV chunks cannot be merged safely; "
            "upload one full audio file with the STT CLI or record WAV chunks"
        )

    params: tuple[int, int, int] | None = None
    frames: list[bytes] = []
    for audio, _mime in chunks:
        with wave.open(io.BytesIO(audio), "rb") as source:
            current = (source.getnchannels(), source.getsampwidth(), source.getframerate())
            if params is None:
                params = current
            elif current != params:
                raise RuntimeError("Stored WAV chunks have different formats")
            frames.append(source.readframes(source.getnframes()))

    output = io.BytesIO()
    assert params is not None
    with wave.open(output, "wb") as target:
        target.setnchannels(params[0])
        target.setsampwidth(params[1])
        target.setframerate(params[2])
        target.writeframes(b"".join(frames))
    return output.getvalue(), "audio/wav", f"consultation-{consultation_id}.wav"
