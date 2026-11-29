"""Environment-driven provider selection (plan .md section 6.2)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    stt_provider: str = os.getenv("STT_PROVIDER", "mock")
    llm_provider: str = os.getenv("LLM_PROVIDER", "mock")
    llm_base_url: str | None = os.getenv("LLM_BASE_URL") or None
    llm_api_key: str | None = os.getenv("LLM_API_KEY") or None
    llm_model: str | None = os.getenv("LLM_MODEL") or None

    # DECISION: default to Sarvam only when a key is present, otherwise browser
    # speech synthesis on the client (6.2 says exactly this).
    tts_provider: str = os.getenv(
        "TTS_PROVIDER", "sarvam" if os.getenv("SARVAM_API_KEY") else "browser"
    )
    sarvam_api_key: str | None = os.getenv("SARVAM_API_KEY") or None
    deepgram_api_key: str | None = os.getenv("DEEPGRAM_API_KEY") or None
    sarvam_tts_model: str = os.getenv("SARVAM_TTS_MODEL", "bulbul:v3")
    sarvam_tts_speaker: str = os.getenv("SARVAM_TTS_SPEAKER", "")
    sarvam_tts_pace: float = float(os.getenv("SARVAM_TTS_PACE", "0.9"))

    confidence_threshold: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.75"))


settings = Settings()


def get_settings() -> Settings:
    return settings
