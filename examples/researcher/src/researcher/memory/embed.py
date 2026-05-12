"""Embedding shim.

Default backend is fastembed (CPU, small, deterministic for our purposes).
Anything callable that maps `list[str] -> list[list[float]]` slots in.
"""

from __future__ import annotations

from typing import Protocol


class Embedder(Protocol):
    """Map texts to dense vectors of fixed dimension."""

    def __call__(self, texts: list[str]) -> list[list[float]]: ...

    @property
    def dim(self) -> int: ...


class FastEmbedEmbedder:
    """fastembed-backed embedder. Lazy-imports the dependency."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5"):
        from fastembed import TextEmbedding

        self.model_name = model_name
        self._model = TextEmbedding(model_name=model_name)
        # Get dim from a probe; fastembed exposes per-model metadata but the
        # easiest portable check is to embed one token and read len(vec).
        self._dim: int | None = None

    @property
    def dim(self) -> int:
        if self._dim is None:
            probe = next(iter(self._model.embed(["x"])))
            self._dim = len(probe)
        return self._dim

    def __call__(self, texts: list[str]) -> list[list[float]]:
        return [list(v) for v in self._model.embed(texts)]


class HashingEmbedder:
    """Tiny deterministic hashing-trick embedder for tests and offline demos.

    Not semantic, but stable across runs and zero-dependency. Useful for
    unit tests; replace with FastEmbedEmbedder in the actual agent.
    """

    def __init__(self, dim: int = 64):
        self._dim = dim

    @property
    def dim(self) -> int:
        return self._dim

    def __call__(self, texts: list[str]) -> list[list[float]]:
        import hashlib
        import math

        out: list[list[float]] = []
        for text in texts:
            v = [0.0] * self._dim
            for tok in text.lower().split():
                h = int(hashlib.blake2s(tok.encode(), digest_size=4).hexdigest(), 16)
                v[h % self._dim] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out
