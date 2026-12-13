from langchain_core.documents import Document
from langchain_core.messages import AIMessage
import pytest

from kmu_rag import llm


class ScriptedChat:
    """Fake chat model. Answers with the first rule whose marker occurs in the prompt.

    rules: list of (marker, response | [responses...]). A list is consumed in order;
    its last element repeats once the others are used up.
    """

    def __init__(self, rules, default: str = "{}"):
        self.rules = [(m, list(r) if isinstance(r, list) else [r]) for m, r in rules]
        self.default = default
        self.calls: list[str] = []

    def invoke(self, messages, *args, **kwargs):
        if isinstance(messages, list):
            text = "\n".join(getattr(m, "content", str(m)) for m in messages)
        else:
            text = str(messages)
        self.calls.append(text)
        for marker, responses in self.rules:
            if marker in text:
                return AIMessage(content=responses.pop(0) if len(responses) > 1 else responses[0])
        return AIMessage(content=self.default)

    def count(self, marker: str) -> int:
        return sum(marker in c for c in self.calls)


@pytest.fixture
def scripted():
    """Install a ScriptedChat: chat = scripted([...rules])."""
    def install(rules, default="{}"):
        chat = ScriptedChat(rules, default)
        llm.set_chat_factory(lambda *args, **kwargs: chat)
        return chat
    yield install
    llm.set_chat_factory(None)


def doc(chunk_id: str, text: str, source_type: str = "pdf", roles=("manager", "user")) -> Document:
    source_id = chunk_id.split("#")[0]
    return Document(page_content=text, metadata={
        "source_id": source_id, "source_type": source_type, "title": source_id, "url": None,
        "access_roles": list(roles), "chunk_id": chunk_id, "heading_path": "",
        "entities": {}, "page": None})
