"""Deterministic test doubles: no Ollama, no HF downloads."""
from __future__ import annotations

import hashlib
import json
import math
import re

from langchain_core.embeddings import Embeddings
from langchain_core.messages import AIMessage


class FakeEmbeddings(Embeddings):
    """Hashed bag-of-words vectors (dim 32, L2-normalized).

    Texts sharing words get similar vectors, so retrieval tests behave sensibly.
    """

    dim = 32

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for tok in re.findall(r"\w+", text.lower()):
            if tok in {"query", "passage"}:
                continue
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            v[h % self.dim] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


class FakeChat:
    """Chat model double. Returns queued responses in call order and records prompts.

    A response may be a str (returned verbatim) or a dict (returned as JSON).
    """

    def __init__(self, responses: list[str | dict] | None = None):
        self.responses: list[str | dict] = list(responses or [])
        self.calls: list[list] = []

    def queue(self, *responses: str | dict) -> None:
        self.responses.extend(responses)

    def invoke(self, messages, *args, **kwargs) -> AIMessage:
        self.calls.append(list(messages) if isinstance(messages, list) else [messages])
        if not self.responses:
            raise AssertionError("FakeChat: no queued response left")
        r = self.responses.pop(0)
        return AIMessage(content=r if isinstance(r, str) else json.dumps(r))
