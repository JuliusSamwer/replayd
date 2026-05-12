"""LLM client surface.

Two backends:
  - OllamaLlm: real model via the Ollama local server. Default for the demo.
  - MockLlm:   deterministic canned-response client for tests and reproducible
               demo recording. Used by default in `demo_baseline_offline.py`.

Both implement the same Protocol so they're swappable. The agent doesn't care
which is active — it just calls .generate(prompt, system).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol


class Llm(Protocol):
    """Minimal LLM interface for the researcher agent."""

    model_id: str

    def generate(self, prompt: str, *, system: str | None = None) -> str: ...


class MockLlm:
    """Deterministic mock. Maps prompts to canned responses via a routing fn.

    The routing function gets `(prompt, system)` and returns a string. If it
    returns None, the fallback `default_response` is used. This is what the
    offline demo uses to stay 100% reproducible.
    """

    model_id = "mock:deterministic"

    def __init__(
        self,
        route: Callable[[str, str | None], str | None],
        default_response: str = "I don't have enough information to answer.",
    ):
        self.route = route
        self.default_response = default_response

    def generate(self, prompt: str, *, system: str | None = None) -> str:
        response = self.route(prompt, system)
        return response if response is not None else self.default_response


class OllamaLlm:
    """Ollama-backed LLM.

    Defaults: qwen2.5:7b-instruct, temperature 0.0. Determinism tier is
    still ADVISORY at the Replayd level — Ollama does not currently expose
    a guaranteed seeded-sampling contract, so we record live, surface diffs
    on replay, and don't make byte-equality claims.
    """

    def __init__(
        self,
        model_id: str = "qwen2.5:7b-instruct",
        host: str = "http://127.0.0.1:11434",
        temperature: float = 0.0,
    ):
        try:
            import ollama
        except ImportError as e:
            raise ImportError(
                "ollama is required for OllamaLlm. Install via "
                "`uv sync --all-extras` or `pip install ollama`."
            ) from e
        self.model_id = model_id
        self.temperature = temperature
        self._client = ollama.Client(host=host)

    def generate(self, prompt: str, *, system: str | None = None) -> str:
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        response = self._client.chat(
            model=self.model_id,
            messages=messages,
            options={"temperature": self.temperature},
        )
        return str(response["message"]["content"])
