"""Abstract LLM client interface + shared JSON-response handling.

Book-generation logic (beginner_reviewer, illustration_planner,
chapter_builder) only ever talks to this interface, never to
``OllamaClient`` directly, so it can run against ``MockLLMClient`` in tests
without a local Ollama server.
"""

from __future__ import annotations

import json
import logging
import re
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

logger = logging.getLogger("book_agent.llm")


class LLMError(Exception):
    """Base class for all LLM-related failures."""


class LLMConnectionError(LLMError):
    """The LLM server could not be reached at all."""


class LLMTimeoutError(LLMError):
    """The LLM server did not respond within the configured timeout."""


class LLMResponseError(LLMError):
    """The LLM server responded, but with an error status or malformed body."""


class LLMClient(ABC):
    @abstractmethod
    def generate(self, prompt: str, *, system_prompt: Optional[str] = None) -> str:
        """Returns the raw text completion. Raises an LLMError subclass on
        failure -- never returns a silent empty string for a real failure."""
        raise NotImplementedError


_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*\n?(.*?)\n?```\s*$", re.DOTALL)


def _strip_code_fence(text: str) -> str:
    text = text.strip()
    match = _CODE_FENCE_RE.match(text)
    if match:
        return match.group(1).strip()
    return text


def _minimal_repair(text: str) -> str:
    """Fixes the handful of JSON mistakes small local models commonly make:
    trailing commas before a closing bracket/brace, and stray text before
    the first '{' or after the last '}'."""
    text = text.strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    text = re.sub(r",\s*([}\]])", r"\1", text)
    return text


def parse_json_response(
    text: str,
    *,
    log_dir: Optional[Path] = None,
    log_name: str = "llm_json_failure",
) -> Optional[dict]:
    """Best-effort JSON parsing of an LLM response.

    Tries the raw text, then a fenced-code-block-stripped version, then a
    minimally repaired version. Returns ``None`` (never raises) if all
    attempts fail, after saving the raw response to ``log_dir`` for manual
    inspection -- callers decide what "no structured review available"
    means for their step.
    """
    candidates = [text, _strip_code_fence(text)]
    candidates.append(_minimal_repair(candidates[-1]))

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(parsed, dict):
            return parsed

    if log_dir is not None:
        try:
            log_dir = Path(log_dir)
            log_dir.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            out_path = log_dir / f"{log_name}-{stamp}.txt"
            out_path.write_text(text, encoding="utf-8")
            logger.warning("LLM応答のJSON解析に失敗しました。生の応答を保存: %s", out_path)
        except OSError as exc:  # pragma: no cover - best-effort logging only
            logger.warning("LLM応答のログ保存にも失敗しました: %s", exc)
    return None
