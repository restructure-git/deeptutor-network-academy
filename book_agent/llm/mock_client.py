"""In-memory LLM stand-in used by every unit test and by ``--mode assemble``
callers that pass ``allow_mock: true`` without a running Ollama server.

Never touches the network. Behavior is fully deterministic and inspectable
via ``.calls``.
"""

from __future__ import annotations

from typing import Optional


class MockLLMClient:
    """Queue-based fake: pops canned responses in order, falling back to
    ``default_response`` once the queue is empty.

    ``responses`` may also be a ``{substring: response}`` mapping, which is
    useful when a test calls ``generate`` for several different prompts and
    wants each to get a specific canned answer regardless of call order.
    """

    def __init__(
        self,
        responses: Optional[list[str] | dict[str, str]] = None,
        default_response: str = "{}",
    ):
        self._by_substring: dict[str, str] = {}
        self._queue: list[str] = []
        if isinstance(responses, dict):
            self._by_substring = dict(responses)
        elif responses:
            self._queue = list(responses)
        self.default_response = default_response
        self.calls: list[tuple[str, Optional[str]]] = []

    def generate(self, prompt: str, *, system_prompt: Optional[str] = None) -> str:
        self.calls.append((prompt, system_prompt))
        for substring, response in self._by_substring.items():
            if substring in prompt:
                return response
        if self._queue:
            return self._queue.pop(0)
        return self.default_response

    @property
    def call_count(self) -> int:
        return len(self.calls)
