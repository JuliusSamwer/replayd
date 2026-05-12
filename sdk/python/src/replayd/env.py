"""Environment records — the replay contract. See RFC-0001 §8."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .cas import CasStore
from .cid import Cid

__all__ = ["EnvRecord", "ModelIdentity", "SamplerConfig", "ToolSpec"]


@dataclass(frozen=True)
class ModelIdentity:
    provider: str = ""
    model_id: str = ""
    model_version: str = ""
    context_window: int = 0
    supports_seeded_sampling: bool = False

    def to_canonical_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model_id": self.model_id,
            "model_version": self.model_version,
            "context_window": self.context_window,
            "supports_seeded_sampling": self.supports_seeded_sampling,
        }


@dataclass(frozen=True)
class ToolSpec:
    name: str
    schema_cid: Cid
    purity: str  # "pure" | "idempotent" | "impure"

    def to_canonical_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "schema_cid": self.schema_cid.to_bytes(),
            "purity": self.purity,
        }


@dataclass(frozen=True)
class SamplerConfig:
    temperature: float = 0.0
    top_p: float = 1.0
    top_k: int | None = None
    max_tokens: int | None = None
    stop_sequences: tuple[str, ...] = ()
    additional: dict[str, Any] = field(default_factory=dict)

    def to_canonical_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "temperature": self.temperature,
            "top_p": self.top_p,
            "stop_sequences": list(self.stop_sequences),
            "additional": dict(self.additional),
        }
        result["top_k"] = self.top_k
        result["max_tokens"] = self.max_tokens
        return result


@dataclass
class EnvRecord:
    """The full environment, content-addressed as `env_cid`. See RFC-0001 §8."""

    replayd_version: str
    model: ModelIdentity = field(default_factory=ModelIdentity)
    tools: tuple[ToolSpec, ...] = ()
    system_prompt_cid: Cid | None = None
    sampler: SamplerConfig = field(default_factory=SamplerConfig)
    rng_seed: int | None = None

    def to_canonical_dict(self) -> dict[str, Any]:
        return {
            "model": self.model.to_canonical_dict(),
            "tools": [t.to_canonical_dict() for t in self.tools],
            "system_prompt_cid": self.system_prompt_cid.to_bytes()
            if self.system_prompt_cid
            else None,
            "sampler": self.sampler.to_canonical_dict(),
            "rng_seed": self.rng_seed,
            "replayd_version": self.replayd_version,
        }

    def store(self, cas: CasStore) -> Cid:
        return cas.put(self.to_canonical_dict())
