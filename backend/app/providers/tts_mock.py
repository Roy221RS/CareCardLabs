"""Offline TTS stub and the marker provider for browser-side synthesis."""

from __future__ import annotations


class MockTTS:
    def supports(self, language: str) -> bool:
        return language in {"hi", "kn", "en"}

    async def synthesize(self, text: str, language: str) -> bytes:
        return b"ID3-MOCK-AUDIO"


class BrowserTTS:
    """No server audio: Member A falls back to window.speechSynthesis."""

    def supports(self, language: str) -> bool:
        return False

    async def synthesize(self, text: str, language: str) -> bytes:
        raise RuntimeError("Browser TTS is handled on the client")
