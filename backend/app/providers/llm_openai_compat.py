"""Optional real LLM provider: any OpenAI-compatible /chat/completions endpoint."""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.config import settings


class OpenAICompatLLM:
    def __init__(self) -> None:
        self._url = (settings.llm_base_url or "").rstrip("/")
        self._key = settings.llm_api_key or ""
        self._model = settings.llm_model or "gpt-4o-mini"

    async def extract(
        self,
        system_prompt: str,
        user_payload: dict[str, Any],
        json_schema: dict[str, Any],
    ) -> dict[str, Any]:
        instructions = (
            system_prompt
            + "\n\nReturn one JSON object matching this schema:\n"
            + json.dumps(json_schema, ensure_ascii=False)
        )
        body = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": instructions},
                {
                    "role": "user",
                    "content": json.dumps(user_payload, ensure_ascii=False),
                },
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0,
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{self._url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self._key}",
                    "Content-Type": "application/json",
                },
                json=body,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
        return json.loads(content)
