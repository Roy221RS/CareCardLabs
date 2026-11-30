"""Member C — Phase 8: Sarvam TTS request shape, chunking and retry."""

from __future__ import annotations

import asyncio
import base64
from types import SimpleNamespace
from typing import Any

import pytest

from app.providers import tts_sarvam


def _settings(speaker: str = "", key: str = "test-key") -> SimpleNamespace:
    return SimpleNamespace(
        sarvam_api_key=key,
        sarvam_tts_model="bulbul:v3",
        sarvam_tts_speaker=speaker,
        sarvam_tts_pace=0.9,
    )


class FakeResponse:
    def __init__(self, status: int, payload: dict[str, Any] | None = None, text: str = ""):
        self.status_code = status
        self._payload = payload or {}
        self.text = text

    def json(self) -> dict[str, Any]:
        return self._payload


class FakeClient:
    def __init__(self, responses: list[FakeResponse], calls: list[dict[str, Any]]) -> None:
        self._responses = responses
        self._calls = calls

    async def __aenter__(self) -> "FakeClient":
        return self

    async def __aexit__(self, *_args: Any) -> None:
        return None

    async def post(self, url: str, headers: dict[str, str], json: dict[str, Any]) -> FakeResponse:
        self._calls.append({"url": url, "headers": headers, "json": json})
        return self._responses.pop(0)


def _install_client(
    monkeypatch: pytest.MonkeyPatch, responses: list[FakeResponse], calls: list[dict[str, Any]]
) -> None:
    monkeypatch.setattr(
        tts_sarvam.httpx,
        "AsyncClient",
        lambda *args, **kwargs: FakeClient(responses, calls),
    )


def _encoded(payload: bytes) -> dict[str, Any]:
    return {"audios": [base64.b64encode(payload).decode("ascii")]}


def test_split_text_respects_sentence_boundaries_and_limit() -> None:
    text = "नमस्ते। " + ("बहुत लंबा वाक्य " * 200) + "\nDolo 650 after food."
    chunks = tts_sarvam.split_text(text, limit=100)
    assert len(chunks) > 1
    assert all(len(chunk) <= 100 for chunk in chunks)
    assert "नमस्ते" in chunks[0]
    assert chunks[-1].endswith("after food.")


def test_synthesize_posts_correct_payload_and_concatenates_audio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(tts_sarvam, "settings", _settings())
    _install_client(
        monkeypatch,
        [FakeResponse(200, _encoded(b"MP3-ONE")), FakeResponse(200, _encoded(b"MP3-TWO"))],
        calls,
    )
    result = asyncio.run(tts_sarvam.SarvamTTS().synthesize("नमस्ते। Dolo 650.", "hi"))
    assert result == b"MP3-ONEMP3-TWO"
    assert calls[0]["url"] == "https://api.sarvam.ai/text-to-speech"
    assert calls[0]["headers"]["api-subscription-key"] == "test-key"
    assert calls[0]["json"]["language_code"] == "hi-IN"
    assert calls[0]["json"]["model"] == "bulbul:v3"
    assert calls[0]["json"]["pace"] == 0.9
    assert calls[0]["json"]["output_audio_codec"] == "mp3"
    assert "speaker" not in calls[0]["json"]
    assert calls[1]["json"]["language_code"] == "hi-IN"


def test_speaker_is_sent_when_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(tts_sarvam, "settings", _settings(speaker="ritu"))
    _install_client(monkeypatch, [FakeResponse(200, _encoded(b"A"))], calls)
    asyncio.run(tts_sarvam.SarvamTTS().synthesize("नमस्ते", "hi"))
    assert calls[0]["json"]["speaker"] == "ritu"


def test_retries_once_after_429(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(tts_sarvam, "settings", _settings())
    monkeypatch.setattr(tts_sarvam.asyncio, "sleep", fake_sleep)
    _install_client(
        monkeypatch,
        [FakeResponse(429, text="quota"), FakeResponse(200, _encoded(b"OK"))],
        calls,
    )
    assert asyncio.run(tts_sarvam.SarvamTTS().synthesize("नमस्ते", "hi")) == b"OK"
    assert len(calls) == 2
    assert sleeps == [1.0]


def test_bad_request_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(tts_sarvam, "settings", _settings())
    _install_client(
        monkeypatch,
        [FakeResponse(400, text="valid speakers: shubh, ritu, priya")],
        calls,
    )
    with pytest.raises(tts_sarvam._Permanent):
        asyncio.run(tts_sarvam.SarvamTTS().synthesize("नमस्ते", "hi"))
    assert len(calls) == 1


def test_supports_requires_key_and_known_language(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tts_sarvam, "settings", _settings(key=""))
    provider = tts_sarvam.SarvamTTS()
    assert not provider.supports("hi")
    monkeypatch.setattr(tts_sarvam, "settings", _settings())
    assert provider.supports("hi") and provider.supports("kn") and provider.supports("en")
    assert not provider.supports("ta")
