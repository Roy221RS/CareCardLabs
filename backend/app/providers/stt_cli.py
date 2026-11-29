"""Command-line smoke test for Sarvam speech-to-text (Member C).

No frontend, no new dependencies:

    python -m app.providers.stt_cli --audio clip.mp3 --dry-run
    python -m app.providers.stt_cli --audio short-hinglish.wav --rest
    python -m app.providers.stt_cli --audio consultation.mp3 --doctor-speaker 0

The default mode is the full Batch API with speaker diarization, which spends
credits. ``--rest`` makes one short-clip request and returns ``unknown``
speakers. The key is read from the repo-root ``.env`` and never printed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any


def _load_dotenv() -> None:
    """Load the repo-root .env for direct CLI runs; never override real env vars."""
    env_path = Path(__file__).resolve().parents[3] / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.split("#", 1)[0].strip()
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv()

from app.config import settings  # noqa: E402 — must follow _load_dotenv()
from app.providers.stt_sarvam import (  # noqa: E402
    SarvamBatchSTT,
    SarvamSTT,
    infer_doctor_speaker,
    normalize_language,
    normalize_speaker_id,
)

_MODES = ("codemix", "transcribe", "verbatim", "translit", "translate")
_LANGUAGES = ("auto", "hi", "kn", "en", "mixed")
_MIME_BY_SUFFIX = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".webm": "audio/webm",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.providers.stt_cli",
        description="Transcribe bilingual doctor/patient audio with Sarvam STT.",
    )
    parser.add_argument("--audio", type=Path, help="WAV/MP3/WebM/etc clip")
    parser.add_argument(
        "--from-json",
        type=Path,
        help="offline relabeling of a saved result; no Sarvam call or credits",
    )
    parser.add_argument(
        "--language",
        choices=_LANGUAGES,
        default="auto",
        help="language hint; auto/mixed lets Sarvam detect code-switching (default: auto)",
    )
    parser.add_argument(
        "--mode",
        choices=_MODES,
        default=os.getenv("SARVAM_STT_MODE", "codemix"),
        help="Saaras v4 output mode (default: codemix)",
    )
    parser.add_argument(
        "--doctor-speaker",
        choices=("auto", "0", "1"),
        default="auto",
        help="speaker ID that is the doctor; auto uses first voice/greeting heuristic",
    )
    parser.add_argument("--num-speakers", type=int, default=2)
    parser.add_argument("--poll-interval", type=float, default=2.0)
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--out", type=Path, help="optional JSON result file")
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--dry-run", action="store_true", help="print request settings only; no API call"
    )
    action.add_argument(
        "--rest",
        action="store_true",
        help="single REST request (≤30 s, speakers unknown) instead of diarized batch",
    )
    return parser


def _emit(summary: dict[str, Any], out: Path | None = None) -> None:
    try:
        rendered = json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True)
        print(rendered)
    except UnicodeEncodeError:
        print(json.dumps(summary, ensure_ascii=True, indent=2, sort_keys=True))
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )


def _fail(message: str, code: int) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return code


def _segment_dicts(items: list[Any]) -> list[dict[str, Any]]:
    return [item.model_dump() if hasattr(item, "model_dump") else dict(item) for item in items]


def _relabel_saved_segments(
    segments: list[dict[str, Any]], doctor_speaker: str
) -> tuple[list[dict[str, Any]], str]:
    """Re-map roles in a saved JSON result without contacting Sarvam.

    Saved segments store `speaker` (doctor/patient/unknown), not Sarvam's raw
    speaker ID. Reconstructing doctor→0 and patient→1 is enough to re-run the
    same mapping rule, including the single-voice "hello doctor" fix.
    """
    entries: list[dict[str, Any]] = []
    targets: list[dict[str, Any]] = []
    for segment in segments:
        text = str(segment.get("text") or "").strip()
        if not text:
            continue
        role = str(segment.get("speaker") or "unknown").lower()
        speaker_id = "0" if role == "doctor" else "1" if role == "patient" else ""
        entries.append(
            {
                "speaker_id": speaker_id,
                "transcript": text,
                "start_time_seconds": float(segment.get("start_ms") or 0) / 1000,
                "end_time_seconds": float(segment.get("end_ms") or 0) / 1000,
            }
        )
        targets.append(segment)

    requested = str(doctor_speaker).strip().lower()
    if requested in {"", "auto"}:
        doctor_id = infer_doctor_speaker(entries)
    else:
        doctor_id = normalize_speaker_id(requested)
    for target, entry in zip(targets, entries):
        speaker_id = normalize_speaker_id(entry["speaker_id"])
        if doctor_id and speaker_id == doctor_id:
            target["speaker"] = "doctor"
        elif speaker_id and len({normalize_speaker_id(item["speaker_id"]) for item in entries}) <= 2:
            target["speaker"] = "patient"
        else:
            target["speaker"] = "unknown"
    return segments, doctor_id


def _relabel_from_json(args: argparse.Namespace) -> int:
    path: Path = args.from_json
    if not path.is_file():
        return _fail(f"JSON file not found: {path}", 2)
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return _fail(f"could not read {path}: {exc}", 2)
    segments = saved.get("segments") if isinstance(saved, dict) else None
    if not isinstance(segments, list):
        return _fail(f"{path} has no segments array", 2)

    fixed, doctor_id = _relabel_saved_segments(segments, args.doctor_speaker)
    summary: dict[str, Any] = {
        "mode": "offline-relabel",
        "source": str(path),
        "doctor_speaker": args.doctor_speaker,
        "doctor_speaker_resolved": doctor_id or "none",
        "segments": fixed,
        "segment_count": len(fixed),
    }
    _emit(summary, args.out)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.from_json is not None:
        return _relabel_from_json(args)
    if args.audio is None:
        return _fail("--audio is required unless --from-json is used", 2)
    audio_path: Path = args.audio
    if not audio_path.is_file():
        return _fail(f"audio file not found: {audio_path}", 2)
    audio = audio_path.read_bytes()
    if not audio:
        return _fail(f"audio file is empty: {audio_path}", 2)
    mime = _MIME_BY_SUFFIX.get(audio_path.suffix.lower(), "application/octet-stream")
    language_code = normalize_language(args.language)
    mode = "rest" if args.rest else "batch-diarized"
    summary: dict[str, Any] = {
        "mode": mode,
        "provider": "SarvamSTT",
        "model": os.getenv("SARVAM_STT_MODEL", "saaras:v4"),
        "output_mode": args.mode,
        "language": args.language,
        "language_code": language_code or "auto",
        "key_configured": bool(settings.sarvam_api_key),
        "audio": str(audio_path),
        "audio_bytes": len(audio),
        "mime": mime,
        "doctor_speaker": args.doctor_speaker,
        "num_speakers": args.num_speakers,
    }

    if args.dry_run:
        summary["dry_run"] = True
        summary["segments"] = []
        _emit(summary, args.out)
        return 0

    try:
        if args.rest:
            provider = SarvamSTT(mode=args.mode)
            items = asyncio.run(
                provider.transcribe_chunk(audio, mime, language_code or args.language)
            )
        else:
            batch = SarvamBatchSTT(
                mode=args.mode,
                num_speakers=args.num_speakers,
                poll_interval=args.poll_interval,
                timeout=args.timeout,
            )
            items = asyncio.run(
                batch.transcribe_file(
                    audio,
                    audio_path.name,
                    mime,
                    language_code or args.language,
                    args.doctor_speaker,
                )
            )
            summary["job_id"] = batch.last_job_id
            summary["doctor_speaker_resolved"] = batch.last_doctor_speaker or "none"
    except Exception as exc:
        return _fail(f"transcription failed: {exc}", 3)

    summary["segments"] = _segment_dicts(items)
    summary["segment_count"] = len(items)
    _emit(summary, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
