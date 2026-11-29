"""Optional real LLM provider: Google Gemini generateContent REST (Member C).

No SDK dependency is needed — only ``httpx``, which the backend already uses.
The provider keeps the same ``extract()`` contract as ``MockLLM`` and
``OpenAICompatLLM``, so ``extractor.py`` does not change.

Safety choices:

* JSON mode is requested, but the Pydantic schema is also placed in the system
  prompt. Gemini's structured-output subset rejects some Pydantic constructs
  (``$defs``, ``anyOf``), so we do not force ``responseSchema``.
* Blocked prompts, missing candidates, empty text and invalid JSON all raise;
  no clinical text is invented or partially returned.
* The API key is read from the environment on each request and never logged.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any

import httpx

_DEFAULT_MODEL = "gemini-3.5-flash-lite"
_DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
_RETRYABLE = {429, 500, 502, 503, 504}
_CODE_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except Exception:
        return (response.text or f"HTTP {response.status_code}")[:300]
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = error.get("message") or error.get("status")
            if message:
                return str(message)[:300]
        if payload.get("message"):
            return str(payload["message"])[:300]
    return (response.text or f"HTTP {response.status_code}")[:300]


async def _post(
    client: httpx.AsyncClient, url: str, headers: dict[str, str], body: dict[str, Any]
) -> httpx.Response:
    """One retry for rate limits and transient server errors; never retry 400."""
    for attempt in range(2):
        try:
            response = await client.post(url, headers=headers, json=body)
        except httpx.TimeoutException:
            if attempt:
                raise
            await asyncio.sleep(1.0)
            continue
        if response.status_code in _RETRYABLE and not attempt:
            await asyncio.sleep(1.0)
            continue
        if response.status_code >= 400:
            raise RuntimeError(
                f"Gemini LLM HTTP {response.status_code}: {_error_message(response)}"
            )
        return response
    raise RuntimeError("Gemini LLM request failed after retry")


def _strip_code_fence(text: str) -> str:
    return _CODE_FENCE.sub("", text).strip()


def _parse_json(text: str) -> dict[str, Any]:
    """Parse a JSON object, tolerating code fences or a short prose wrapper."""
    cleaned = _strip_code_fence(text)
    try:
        data = json.loads(cleaned)
    except ValueError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end <= start:
            raise
        data = json.loads(cleaned[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("Gemini LLM returned JSON that is not an object")
    return data


def _response_text(payload: dict[str, Any]) -> str:
    feedback = payload.get("promptFeedback")
    if isinstance(feedback, dict) and feedback.get("blockReason"):
        raise RuntimeError(f"Gemini LLM blocked the prompt: {feedback['blockReason']}")

    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise RuntimeError("Gemini LLM returned no candidates")
    candidate = candidates[0]
    if not isinstance(candidate, dict):
        raise RuntimeError("Gemini LLM returned an invalid candidate")

    finish = candidate.get("finishReason")
    if finish and finish != "STOP":
        raise RuntimeError(f"Gemini LLM stopped early: {finish}")

    content = candidate.get("content")
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list):
        raise RuntimeError("Gemini LLM returned no content parts")
    text = "".join(
        str(part.get("text") or "")
        for part in parts
        if isinstance(part, dict) and part.get("text")
    ).strip()
    if not text:
        raise RuntimeError("Gemini LLM returned empty content")
    return text


class GeminiLLM:
    """Google Gemini text extraction via ``models/{model}:generateContent``."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
    ) -> None:
        # Explicit arguments are for tests; production reads the environment per
        # request, so a key exported after startup is picked up without
        # recreating the provider.
        self._api_key = api_key
        self._model = model
        self._base_url = base_url
        self._timeout = timeout

    def _config(self) -> tuple[str, str, str, float]:
        api_key = self._api_key if self._api_key is not None else _env("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is required for Gemini LLM")
        model = self._model or _env("GEMINI_MODEL") or _DEFAULT_MODEL
        base_url = (
            self._base_url or _env("GEMINI_BASE_URL") or _DEFAULT_BASE_URL
        ).rstrip("/")
        raw_timeout = self._timeout or _env("GEMINI_TIMEOUT") or "60"
        try:
            timeout = float(raw_timeout)
        except ValueError:
            timeout = 60.0
        return api_key, model, base_url, timeout

    async def extract(
        self,
        system_prompt: str,
        user_payload: dict[str, Any],
        json_schema: dict[str, Any],
    ) -> dict[str, Any]:
        api_key, model, base_url, timeout = self._config()
        instructions = (
            system_prompt
            + "\n\nReturn one JSON object matching this schema:\n"
            + json.dumps(json_schema, ensure_ascii=False)
        )
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": instructions}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": json.dumps(user_payload, ensure_ascii=False)}],
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "maxOutputTokens": 4096,
            },
        }
        headers = {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        }
        url = f"{base_url}/models/{model}:generateContent"
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await _post(client, url, headers, body)
        payload = response.json()
        if not isinstance(payload, dict):
            raise RuntimeError("Gemini LLM returned an invalid response")
        return _parse_json(_response_text(payload))
