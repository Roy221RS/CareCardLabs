"""Small command-line smoke test for the TTS provider (Member C).

No new dependencies and no frontend needed:

    python -m app.providers.tts_cli --dry-run --language hi
    python -m app.providers.tts_cli --mock --language en --out tts-test.mp3
    python -m app.providers.tts_cli --language hi --out tts-test.mp3   # live, spends credits

`--dry-run` and `--mock` never call Sarvam. Live mode uses the key in `.env`,
writes the returned MP3 to --out and prints a redacted summary (never the key).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path


def _load_dotenv() -> None:
    """Load the repo-root .env for direct CLI runs (Docker does this for the app).

    Stdlib only, and never overrides variables already set in the process.
    """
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
from app.providers.base import get_tts
from app.providers.tts_mock import MockTTS
from app.providers.tts_sarvam import LANGUAGE_CODES, split_text

_DEMO_IDS = (
    "hinglish_fever_penicillin",
    "kanglish_child_fever",
    "hinglish_duplicate_paracetamol",
)

_DEFAULT_TEXT = {
    "hi": "नमस्ते। डोलो 650 भोजन के बाद लें। पानी ज़्यादा पिएँ और आराम करें।",
    "kn": "ನಮಸ್ಕಾರ. ಡೊಲೊ 650 ಊಟದ ನಂತರ ತೆಗೆದುಕೊಳ್ಳಿ. ಸಾಕಷ್ಟು ನೀರು ಕುಡಿಯಿರಿ.",
    "en": "Hello. Take Dolo 650 after food. Drink plenty of water and rest.",
}

_DEMO_LANGUAGE = {
    "hinglish_fever_penicillin": "hi",
    "kanglish_child_fever": "kn",
    "hinglish_duplicate_paracetamol": "hi",
}

_DEMO_TEXT = {
    "hinglish_fever_penicillin": (
        "नमस्ते, रमेश जी। ऑगमेंटिन 625 दिन में दो बार भोजन के बाद पाँच दिन लें। "
        "डोलो 650 दिन में तीन बार भोजन के बाद तीन दिन लें। पानी ज़्यादा पिएँ।"
    ),
    "kanglish_child_fever": (
        "ನಮಸ್ಕಾರ. ಡೊಲೊ 650 ಊಟದ ನಂತರ ದಿನಕ್ಕೆ ಮೂರು ಬಾರಿ ಮೂರು ದಿನ ನೀಡಿ. "
        "ಸಾಕಷ್ಟು ನೀರು ಕುಡಿಸಿ ಮತ್ತು ವಿಶ್ರಾಂತಿ ನೀಡಿ."
    ),
    "hinglish_duplicate_paracetamol": (
        "नमस्ते, लक्ष्मी जी। डोलो 650 दिन में तीन बार भोजन के बाद तीन दिन लें। "
        "अगर बुखार बढ़े तो तुरंत डॉक्टर से मिलें।"
    ),
}


def _configured_provider() -> str:
    name = (settings.tts_provider or "").lower()
    if name in {"", "auto"}:
        return "sarvam" if settings.sarvam_api_key else "browser"
    return name


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.providers.tts_cli",
        description="Smoke-test text-to-speech without the frontend.",
    )
    parser.add_argument(
        "--language",
        choices=sorted(LANGUAGE_CODES),
        default=None,
        help="care-card language (default: hi, or the demo script's language)",
    )
    text_group = parser.add_mutually_exclusive_group()
    text_group.add_argument("--text", help="text to synthesise")
    text_group.add_argument(
        "--demo",
        choices=_DEMO_IDS,
        help="use a short preset from one of the demo scripts",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="output MP3 path (default: a temp file named for the language)",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="print the request summary only; no provider call",
    )
    mode_group.add_argument(
        "--mock",
        action="store_true",
        help="use the offline mock; no provider call or API credits",
    )
    return parser


def _emit(summary: dict[str, object]) -> None:
    # ASCII-only JSON: safe on Windows consoles and easy to parse in tests.
    print(json.dumps(summary, ensure_ascii=True, sort_keys=True))


def _fail(message: str, code: int) -> int:
    print(f"ERROR: {message}", file=sys.stderr)
    return code


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    language = args.language or _DEMO_LANGUAGE.get(args.demo or "", "hi")
    text = (
        args.text
        if args.text is not None
        else _DEMO_TEXT.get(args.demo or "", _DEFAULT_TEXT[language])
    )
    if not text.strip():
        return _fail("--text must not be empty", 2)

    out = args.out or Path(tempfile.gettempdir()) / f"tts-test-{language}.mp3"
    chunks = split_text(text)
    mode = "dry-run" if args.dry_run else "mock" if args.mock else "live"
    summary: dict[str, object] = {
        "mode": mode,
        "language": language,
        "language_code": LANGUAGE_CODES[language],
        "provider": _configured_provider() if mode == "dry-run" else "",
        "model": settings.sarvam_tts_model,
        "speaker": settings.sarvam_tts_speaker or "(model default)",
        "pace": settings.sarvam_tts_pace,
        "key_configured": bool(settings.sarvam_api_key),
        "text_chars": len(text),
        "chunks": len(chunks),
        "output": str(out),
    }

    if args.dry_run:
        _emit(summary)
        return 0

    audio: bytes
    if args.mock:
        summary["provider"] = "mock"
        audio = asyncio.run(MockTTS().synthesize(text, language))
    else:
        try:
            provider = get_tts()
        except Exception as exc:
            return _fail(f"provider unavailable: {exc}", 3)
        summary["provider"] = type(provider).__name__
        try:
            supported = provider.supports(language)
        except Exception as exc:
            return _fail(f"provider support check failed: {exc}", 3)
        if not supported:
            return _fail(
                f"TTS not available for {language} with provider "
                f"{summary['provider']}; use --dry-run or --mock",
                2,
            )
        try:
            audio = asyncio.run(provider.synthesize(text, language))
        except Exception as exc:
            return _fail(f"synthesis failed: {exc}", 3)

    if not audio:
        return _fail("provider returned no audio", 3)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(audio)
    except OSError as exc:
        return _fail(f"could not write {out}: {exc}", 3)

    summary["bytes_written"] = len(audio)
    _emit(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
