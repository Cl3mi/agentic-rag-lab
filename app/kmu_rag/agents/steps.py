"""Step recording for the explainability trace ("Entscheidungsweg")."""
from __future__ import annotations

import time

from kmu_rag.types import Step


class StepTimer:
    def __init__(self) -> None:
        self._t0 = time.perf_counter()

    def ms(self) -> int:
        return int((time.perf_counter() - self._t0) * 1000)


def add_step(state: dict, name: str, detail: str, timer: StepTimer, **data) -> list[Step]:
    return [*state.get("steps", []), Step(name=name, detail=detail, data=data, ms=timer.ms())]
