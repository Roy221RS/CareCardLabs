"""Provider protocols and environment-driven factories (plan section 6.2)."""

from __future__ import annotations

import os
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from app.config import settings


class STTSegment(BaseModel):
    speaker: Literal["doctor", "patient", "unknown"]
    text: str
    language: Literal["hi", "kn", "en", "mixed"]
    confidence: float
    start_ms: int
    end_ms: int


class STTProvider(Protocol):
    async def transcribe_chunk(
        self, audio: bytes, mime: str, hint_lang: str | None
    ) -> list[STTSegment]: ...


class LLMProvider(Protocol):
    async def extract(
        self,
        system_prompt: str,
        user_payload: dict[str, Any],
        json_schema: dict[str, Any],
    ) -> dict[str, Any]: ...


class TTSProvider(Protocol):
    def supports(self, language: str) -> bool: ...

    async def synthesize(self, text: str, language: str) -> bytes: ...


_NO_LIVE_STT = "No live speech provider configured — use demo mode or paste transcript"


def get_stt() -> STTProvider:
    """Return the configured speech provider, or fail with a clear 503 message.

    ``mock`` deliberately returns no segments — it must never invent clinical
    speech. ``sarvam`` uses Saaras v4 REST for live 5-second chunks; batch
    diarization is applied after the consultation ends (Member C helper).
    Deepgram is intentionally deferred for this build.
    """
    name = (settings.stt_provider or "mock").lower()
    if name == "mock":
        from .stt_mock import MockSTT

        return MockSTT()
    if name == "sarvam":
        if not settings.sarvam_api_key:
            raise RuntimeError("SARVAM_API_KEY is required for Sarvam STT")
        from .stt_sarvam import SarvamSTT

        return SarvamSTT()
    raise RuntimeError(_NO_LIVE_STT)


def get_llm() -> LLMProvider:
    name = (settings.llm_provider or "mock").lower()
    if name == "openai_compat":
        if not settings.llm_base_url or not settings.llm_api_key:
            raise RuntimeError("LLM_BASE_URL and LLM_API_KEY are required for openai_compat")
        from .llm_openai_compat import OpenAICompatLLM

        return OpenAICompatLLM()
    if name == "gemini":
        if not os.getenv("GEMINI_API_KEY"):
            raise RuntimeError("GEMINI_API_KEY is required for Gemini LLM")
        from .llm_gemini import GeminiLLM

        return GeminiLLM()
    from .llm_mock import MockLLM

    return MockLLM()


def get_tts() -> TTSProvider:
    name = (settings.tts_provider or "").lower()
    # DECISION: a blank TTS_PROVIDER means "auto" — Sarvam when a key exists,
    # otherwise browser synthesis on the client.
    if name == "auto" or not name:
        name = "sarvam" if settings.sarvam_api_key else "browser"
    if name == "sarvam":
        from .tts_sarvam import SarvamTTS

        return SarvamTTS()
    if name == "mock":
        from .tts_mock import MockTTS

        return MockTTS()
    from .tts_mock import BrowserTTS

    return BrowserTTS()
