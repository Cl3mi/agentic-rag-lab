"""Graph factory: picks the graph for a PipelineConfig."""
from __future__ import annotations

from functools import lru_cache

from kmu_rag.config import PipelineConfig


@lru_cache(maxsize=32)
def build_graph(config: PipelineConfig):
    if config.agents:
        raise NotImplementedError("agents=True is implemented in M5")
    from kmu_rag.agents.single import build_single_graph

    return build_single_graph(config)
