"""Member C — Gemini generateContent provider (mocked HTTP, no credits)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from app.providers import llm_gemini


class FakeResponse:
    def __init__(self, status: int, payload: dict[str, Any] | None = None, text: str = ""):
        self.status_code = status
        self._payload = payload if payload is not None else {}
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

    async def post(self, url: str, **kwargs: Any) -> FakeResponse:
        self._calls.append({"url": url, **kwargs})
        return self._responses.pop(0)


def _install_client(
    monkeypatch: pytest.MonkeyPatch, responses: list[FakeResponse], calls: list[dict[str, Any]]
) -> None:
    monkeypatch.setattr(
        llm_gemini.httpx,
        "AsyncClient",
        lambda *args, **kwargs: FakeClient(responses, calls),
    )


def _candidate(text: str, finish: str = "STOP") -> dict[str, Any]:
    return {
        "candidates": [
            {
                "content": {"parts": [{"text": text}], "role": "model"},
                "finishReason": finish,
            }
        ]
    }


def test_extract_posts_gemini_request_and_parses_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []
    _install_client(
        monkeypatch, [FakeResponse(200, _candidate('{"chief_complaint":"Fever"}'))], calls
    )
    llm = llm_gemini.GeminiLLM(api_key="test-key", model="gemini-3.5-flash-lite")

    result = asyncio.run(
        llm.extract("SYSTEM PROMPT", {"kind": "soap"}, {"type": "object"})
    )

    assert result == {"chief_complaint": "Fever"}
    assert len(calls) == 1
    call = calls[0]
    assert (
        call["url"]
        == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
    )
    assert call["headers"]["x-goog-api-key"] == "test-key"
    body = call["json"]
    system_text = body["systemInstruction"]["parts"][0]["text"]
    assert system_text.startswith("SYSTEM PROMPT")
    assert "matching this schema" in system_text
    assert body["contents"][0]["parts"][0]["text"] == json.dumps(
        {"kind": "soap"}, ensure_ascii=False
    )
    generation = body["generationConfig"]
    assert generation["responseMimeType"] == "application/json"
    assert "temperature" not in generation  # deprecated on newer Gemini models


def test_environment_config_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setenv("GEMINI_API_KEY", "env-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-4-hydrogen")
    monkeypatch.setenv("GEMINI_BASE_URL", "https://example.test/v1beta/")
    _install_client(monkeypatch, [FakeResponse(200, _candidate("{}"))], calls)

    asyncio.run(llm_gemini.GeminiLLM().extract("S", {}, {}))

    assert calls[0]["headers"]["x-goog-api-key"] == "env-key"
    assert (
        calls[0]["url"]
        == "https://example.test/v1beta/models/gemini-4-hydrogen:generateContent"
    )


def test_markdown_fenced_json_is_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    _install_client(
        monkeypatch,
        [FakeResponse(200, _candidate('```json\n{"greeting":"नमस्ते"}\n```'))],
        calls,
    )
    result = asyncio.run(
        llm_gemini.GeminiLLM(api_key="test-key").extract("S", {}, {})
    )
    assert result == {"greeting": "नमस्ते"}


def test_blocked_prompt_raises_without_inventing_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []
    _install_client(
        monkeypatch,
        [FakeResponse(200, {"promptFeedback": {"blockReason": "SAFETY"}})],
        calls,
    )
    with pytest.raises(RuntimeError, match="blocked the prompt: SAFETY"):
        asyncio.run(llm_gemini.GeminiLLM(api_key="test-key").extract("S", {}, {}))


def test_early_finish_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    _install_client(
        monkeypatch,
        [FakeResponse(200, _candidate("{}", finish="MAX_TOKENS"))],
        calls,
    )
    with pytest.raises(RuntimeError, match="stopped early: MAX_TOKENS"):
        asyncio.run(llm_gemini.GeminiLLM(api_key="test-key").extract("S", {}, {}))


def test_rate_limit_is_retried_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    sleeps: list[float] = []
    _install_client(
        monkeypatch,
        [
            FakeResponse(429, text="quota exceeded"),
            FakeResponse(200, _candidate('{"ok":true}')),
        ],
        calls,
    )

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(llm_gemini.asyncio, "sleep", fake_sleep)
    result = asyncio.run(llm_gemini.GeminiLLM(api_key="test-key").extract("S", {}, {}))

    assert result == {"ok": True}
    assert len(calls) == 2
    assert sleeps == [1.0]


def test_bad_request_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    _install_client(
        monkeypatch,
        [FakeResponse(400, {"error": {"message": "invalid model"}})],
        calls,
    )
    with pytest.raises(RuntimeError, match="HTTP 400: invalid model"):
        asyncio.run(llm_gemini.GeminiLLM(api_key="test-key").extract("S", {}, {}))
    assert len(calls) == 1


def test_missing_key_raises_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY is required"):
        asyncio.run(llm_gemini.GeminiLLM().extract("S", {}, {}))
