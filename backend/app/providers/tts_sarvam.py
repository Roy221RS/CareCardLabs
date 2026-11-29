"""Sarvam Bulbul TTS provider (Member C, plan section 9 phase 8).

Verified against https://docs.sarvam.ai/api-reference/text-to-speech/convert :
POST https://api.sarvam.ai/text-to-speech with `api-subscription-key`, base64
`audios` in the response, 2,500 characters max per REST request, and model-specific
speaker names. A 400 lists the valid speakers, so we log its body.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import re
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_URL = "https://api.sarvam.ai/text-to-speech"
_MAX_CHARS = 2000  # below the documented 2,500-character REST limit
LANGUAGE_CODES = {"hi": "hi-IN", "kn": "kn-IN", "en": "en-IN"}
_SENTENCE_SPLIT = re.compile(r"(?<=[।.!?])\s+")


class _Retryable(Exception):
    pass


class _Permanent(Exception):
    pass


def split_text(text: str, limit: int = _MAX_CHARS) -> list[str]:
    """Split on sentence boundaries, then hard-wrap any over-long sentence."""
    chunks: list[str] = []
    for paragraph in (text or "").splitlines():
        for sentence in _SENTENCE_SPLIT.split(paragraph):
            sentence = sentence.strip()
            if not sentence:
                continue
            while len(sentence) > limit:
                cut = sentence.rfind(" ", 0, limit)
                if cut <= 0:
                    cut = limit
                chunks.append(sentence[:cut].strip())
                sentence = sentence[cut:].strip()
            if sentence:
                chunks.append(sentence)
    return chunks


async def _post(payload: dict[str, Any]) -> bytes:
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            _URL,
            headers={
                "api-subscription-key": settings.sarvam_api_key or "",
                "Content-Type": "application/json",
            },
            json=payload,
        )
    if response.status_code == 429 or 500 <= response.status_code:
        raise _Retryable(f"Sarvam TTS status {response.status_code}")
    if response.status_code >= 400:
        # v3 and v4-flash have different speaker names; the 400 response lists
        # the valid ones for the configured model.
        logger.error("Sarvam TTS %s: %s", response.status_code, response.text)
        raise _Permanent(f"Sarvam TTS status {response.status_code}")
    audios = response.json().get("audios") or []
    if not audios:
        raise _Permanent("Sarvam TTS returned no audio")
    return b"".join(base64.b64decode(item) for item in audios)


class SarvamTTS:
    def supports(self, language: str) -> bool:
        return bool(settings.sarvam_api_key) and language in LANGUAGE_CODES

    async def synthesize(self, text: str, language: str) -> bytes:
        code = LANGUAGE_CODES.get(language)
        if not code or not settings.sarvam_api_key:
            raise _Permanent(f"TTS unavailable for {language}")
        audio_parts: list[bytes] = []
        for chunk in split_text(text):
            payload: dict[str, Any] = {
                "text": chunk,
                "language_code": code,
                "model": settings.sarvam_tts_model,
                "pace": settings.sarvam_tts_pace,
                "output_audio_codec": "mp3",
            }
            # DECISION: blank speaker means "use the model default" (shubh on
            # bulbul:v3, shubh_enhi_ads on bulbul:v4-flash). Listen tests in the
            # demo can set SARVAM_TTS_SPEAKER later.
            if settings.sarvam_tts_speaker:
                payload["speaker"] = settings.sarvam_tts_speaker
            try:
                audio_parts.append(await _post(payload))
            except _Retryable:
                await asyncio.sleep(1.0)
                audio_parts.append(await _post(payload))
        return b"".join(audio_parts)
