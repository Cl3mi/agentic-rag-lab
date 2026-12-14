"""Pipeline configuration: ablation flags and named presets.

Presets R0..R4 add one retrieval measure each (ablation track 1). S0 reproduces the
prototype's HEAD behaviour; S1/S2 are the agent system without/with reflector,
built on the best retrieval preset (track 2).
"""
from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from kmu_rag.settings import get_settings

log = logging.getLogger(__name__)


class FinetunedModelMissing(RuntimeError):
    """embedding="finetuned" was requested but the model directory does not exist.

    Raised instead of silently using base embeddings (R4 must never become R3: ablation validity).
    """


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
    legacy_grader: bool = False
    # Set by get_preset when an agent preset (S1/S2) fell back from this embedding kind
    # (e.g. "finetuned" -> "base"); None otherwise. Report it alongside results.
    fallback_from: str | None = None

    def index_key(self) -> str:
        return f"{self.chunking}-{self.embedding}"


_RETRIEVAL_ONLY = dict(agents=False, reflector=False, web_search=False)

PRESETS: dict[str, PipelineConfig] = {
    "R0": PipelineConfig(name="R0", chunking="fixed", retrieval="dense", rerank=False,
                         embedding="base", **_RETRIEVAL_ONLY),
    "R1": PipelineConfig(name="R1", chunking="structure", retrieval="dense", rerank=False,
                         embedding="base", **_RETRIEVAL_ONLY),
    "R2": PipelineConfig(name="R2", chunking="structure", retrieval="hybrid", rerank=False,
                         embedding="base", **_RETRIEVAL_ONLY),
    "R3": PipelineConfig(name="R3", chunking="structure", retrieval="hybrid", rerank=True,
                         embedding="base", **_RETRIEVAL_ONLY),
    "R4": PipelineConfig(name="R4", chunking="structure", retrieval="hybrid", rerank=True,
                         embedding="finetuned", **_RETRIEVAL_ONLY),
    "S0": PipelineConfig(name="S0", chunking="fixed", retrieval="dense", rerank=False,
                         embedding="base", source_types=("pdf",), legacy_grader=True,
                         **_RETRIEVAL_ONLY),
}

# M8 may set this to the best measured R preset; document the change in the report.
BEST_RETRIEVAL: str = "R4"


def _system_preset(name: str, reflector: bool) -> PipelineConfig:
    best = PRESETS[BEST_RETRIEVAL]
    return replace(best, name=name, agents=True, reflector=reflector, web_search=True,
                   source_types=None, legacy_grader=False)


PRESETS["S1"] = _system_preset("S1", reflector=False)
PRESETS["S2"] = _system_preset("S2", reflector=True)

def _default_preset(env_value: str | None) -> str:
    """Preset used when none is selected: ``DEFAULT_PRESET`` from the environment (e.g. the public demo
    sets S1), else the full system S2. An unknown name falls back to S2 instead of breaking start-up."""
    name = (env_value or "").strip()
    if not name:
        return "S2"
    if name not in PRESETS:
        log.warning("Unknown DEFAULT_PRESET %r (known: %s); using S2", name, ", ".join(PRESETS))
        return "S2"
    return name


DEFAULT_PRESET: str = _default_preset(os.environ.get("DEFAULT_PRESET"))


_FALLBACK_WARNED: set[str] = set()
_FALLBACK_LOCK = threading.Lock()


def ensure_embedding_available(config: PipelineConfig) -> None:
    """Raise FinetunedModelMissing if `config` needs the fine-tuned model and it is absent."""
    from kmu_rag.ingestion.embeddings import finetuned_available

    if config.embedding == "finetuned" and not finetuned_available():
        model_path = Path(get_settings().embed_model_finetuned)
        raise FinetunedModelMissing(
            f"Fine-tuned Embedding-Modell fehlt / Fine-tuned embedding model missing: {model_path}. "
            f"Preset {config.name} (embedding=finetuned) weicht bewusst nicht auf base aus, "
            f"damit die Ablation gueltig bleibt / does not fall back to base on purpose. "
            f"Bitte zuerst `make finetune` (M7 fine-tuning step) ausfuehren / run `make finetune` first.")


def get_preset(name: str) -> PipelineConfig:
    try:
        cfg = PRESETS[name]
    except KeyError:
        raise ValueError(f"Unknown preset {name!r}; known: {', '.join(PRESETS)}") from None
    if cfg.agents and cfg.embedding == "finetuned":
        model_path = Path(get_settings().embed_model_finetuned)
        if not model_path.exists():
            with _FALLBACK_LOCK:
                first = name not in _FALLBACK_WARNED
                _FALLBACK_WARNED.add(name)
            if first:
                log.warning("Fine-tuned embedding model %s missing; preset %s uses base embeddings",
                            model_path, name)
            cfg = replace(cfg, embedding="base", fallback_from="finetuned")
    return cfg
