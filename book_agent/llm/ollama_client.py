"""Talks to a local Ollama server over its OpenAI-compatible HTTP API.

Uses only the standard library (``urllib``) rather than adding a
``requests`` dependency to this repo. Mirrors the endpoint shape already
configured for DeepTutor in ``data/user/settings/model_catalog.json``
(``base_url: http://localhost:11434/v1``), so the same Ollama install works
for both DeepTutor and book_agent without extra setup.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from typing import Optional

from book_agent.llm.base import LLMConnectionError, LLMResponseError, LLMTimeoutError

logger = logging.getLogger("book_agent.llm.ollama")


class OllamaClient:
    def __init__(
        self,
        model: str,
        *,
        base_url: str = "http://localhost:11434/v1",
        temperature: float = 0.3,
        timeout_seconds: int = 180,
        api_key: str = "ollama",
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.timeout_seconds = timeout_seconds
        self.api_key = api_key

    def generate(self, prompt: str, *, system_prompt: Optional[str] = None) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        body = json.dumps(
            {
                "model": self.model,
                "messages": messages,
                "temperature": self.temperature,
                "stream": False,
            }
        ).encode("utf-8")

        url = f"{self.base_url}/chat/completions"
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise LLMResponseError(
                f"Ollamaがエラーを返しました (HTTP {exc.code}): {detail}"
            ) from exc
        except TimeoutError as exc:
            raise LLMTimeoutError(
                f"Ollamaが{self.timeout_seconds}秒以内に応答しませんでした "
                f"(model={self.model})。モデルが大きすぎる可能性があります。"
            ) from exc
        except urllib.error.URLError as exc:
            raise LLMConnectionError(
                f"Ollamaに接続できません ({url})。"
                "`ollama serve` が起動しているか確認してください。"
                f" 詳細: {exc.reason}"
            ) from exc

        try:
            parsed = json.loads(raw)
            return parsed["choices"][0]["message"]["content"]
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise LLMResponseError(
                f"Ollamaの応答を解析できませんでした: {raw[:300]}"
            ) from exc
