"""Pipeline configuration flags and named ablation presets."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal


@dataclass(frozen=True)
class PipelineConfig:
    name: str = "custom"
    chunking: Literal["fixed", "structure"] = "structure"
    retrieval: Literal["dense", "hybrid"] = "hybrid"
    rerank: bool = True
    embedding: Literal["base", "finetuned"] = "finetuned"
    agents: bool = True
    reflector: bool = True
    web_search: bool = True
    source_types: tuple[str, ...] | None = None
    k: int = 5
    max_runs: int = 3

    def index_key(self) -> str:
        return f"{self.chunking}-{self.embedding}"


_RETRIEVAL_ONLY = dict(agents=False, reflector=False, web_search=False)

_R = {
    "R0": PipelineConfig("R0", "fixed", "dense", False, "base", **_RETRIEVAL_ONLY),
    "R1": PipelineConfig("R1", "structure", "dense", False, "base", **_RETRIEVAL_ONLY),
    "R2": PipelineConfig("R2", "structure", "hybrid", False, "base", **_RETRIEVAL_ONLY),
    "R3": PipelineConfig("R3", "structure", "hybrid", True, "base", **_RETRIEVAL_ONLY),
    "R4": PipelineConfig("R4", "structure", "hybrid", True, "finetuned", **_RETRIEVAL_ONLY),
}

# M8 may change this to the best measured R preset (and must document why).
BEST_RETRIEVAL: str = "R4"

_best = _R[BEST_RETRIEVAL]

PRESETS: dict[str, PipelineConfig] = {
    **_R,
    # HEAD behaviour: PDF-only, retrieve -> grade -> generate with the old grader loop.
    "S0": PipelineConfig("S0", "fixed", "dense", False, "base", source_types=("pdf",), **_RETRIEVAL_ONLY),
    "S1": replace(_best, name="S1", agents=True, reflector=False, web_search=True),
    "S2": replace(_best, name="S2", agents=True, reflector=True, web_search=True),
}

DEFAULT_PRESET: str = "S0"  # M5 switches this to "S2"


def get_preset(name: str) -> PipelineConfig:
    return PRESETS[name]
