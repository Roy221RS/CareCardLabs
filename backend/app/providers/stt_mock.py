"""Offline STT stub.

 DECISION: returns no segments rather than canned clinical text. Demo mode
 replays scripted segments over WebSocket and does not use this provider.
"""

from __future__ import annotations

from .models import STTSegment


class MockSTT:
    async def transcribe_chunk(
        self, audio: bytes, mime: str, hint_lang: str | None
    ) -> list[STTSegment]:
        return []
