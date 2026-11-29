"""Lazy bridges to Member C's provider factories.

Tests inject stand-ins via ``sys.modules``; production imports C's real modules
once they land, with no changes at call sites.
"""

from __future__ import annotations

from app.config import settings


def get_stt():
    from app.providers.base import get_stt as factory

    return factory()


def get_llm():
    from app.providers.base import get_llm as factory

    return factory()


def get_tts():
    from app.providers.base import get_tts as factory

    return factory()


def stt_is_configured() -> bool:
    """A live microphone needs a real provider; the mock is demo-only."""
    return settings.stt_provider in {"sarvam", "deepgram"} or bool(
        settings.sarvam_api_key or settings.deepgram_api_key
    )


def tts_is_configured() -> bool:
    """Server-side audio needs Sarvam; otherwise the browser speaks the card."""
    return settings.tts_provider == "sarvam" and bool(settings.sarvam_api_key)
