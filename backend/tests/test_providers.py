"""Member C — Phase 7: provider factories fail clearly without live STT."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from app.providers import base
from app.providers.llm_gemini import GeminiLLM
from app.providers.llm_mock import MockLLM
from app.providers.stt_mock import MockSTT
from app.providers.stt_sarvam import SarvamSTT
from app.providers.tts_mock import BrowserTTS
from app.providers.tts_sarvam import SarvamTTS


def _settings(**overrides: Any) -> SimpleNamespace:
    values: dict[str, Any] = {
        "stt_provider": "mock",
        "llm_provider": "mock",
        "llm_base_url": None,
        "llm_api_key": None,
        "llm_model": None,
        "tts_provider": "",
        "sarvam_api_key": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_get_stt_mock_returns_no_clinical_segments(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "settings", _settings(stt_provider="mock"))
    provider = base.get_stt()
    assert isinstance(provider, MockSTT)
    assert asyncio.run(provider.transcribe_chunk(b"audio", "audio/webm", None)) == []


def test_get_stt_sarvam_returns_live_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        base, "settings", _settings(stt_provider="sarvam", sarvam_api_key="test-key")
    )
    assert isinstance(base.get_stt(), SarvamSTT)


def test_get_stt_sarvam_requires_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "settings", _settings(stt_provider="sarvam"))
    with pytest.raises(RuntimeError, match="SARVAM_API_KEY is required"):
        base.get_stt()


def test_unknown_live_stt_is_deferred_with_clear_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(base, "settings", _settings(stt_provider="deepgram"))
    with pytest.raises(RuntimeError, match="use demo mode or paste transcript"):
        base.get_stt()


def test_get_llm_defaults_to_offline_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "settings", _settings())
    assert isinstance(base.get_llm(), MockLLM)


def test_openai_compat_requires_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "settings", _settings(llm_provider="openai_compat"))
    with pytest.raises(RuntimeError, match="LLM_BASE_URL and LLM_API_KEY"):
        base.get_llm()


def test_get_llm_gemini_returns_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(base, "settings", _settings(llm_provider="gemini"))
    assert isinstance(base.get_llm(), GeminiLLM)


def test_get_llm_gemini_requires_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(base, "settings", _settings(llm_provider="gemini"))
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY is required"):
        base.get_llm()


def test_tts_auto_selects_sarvam_only_with_a_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(base, "settings", _settings(sarvam_api_key="test-key"))
    assert isinstance(base.get_tts(), SarvamTTS)
    monkeypatch.setattr(base, "settings", _settings())
    assert isinstance(base.get_tts(), BrowserTTS)
