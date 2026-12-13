# M6 — UI (Explainability, Feedback, Knowledge Page) and Phoenix Tracing

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans. Read `00-index.md` (conventions + contracts) first. Steps use `- [ ]`.

**Goal:** Replace the minimal M1 Streamlit chat with the final multipage UI: Chat (role selector, expert-mode preset selector, answers with source cards, expandable "Entscheidungsweg", feedback 👍/👎 + comment), Wissensbasis (upload with role selection → automatic indexing, "Jetzt synchronisieren" with diff summary, indexed-sources table, last sync time) and Feedback (statistics). Add self-hosted Arize Phoenix tracing (LangSmith substitute). Delete the legacy `app/agent/agent_ui.py`.

**Prerequisites:** M1–M5 complete. `answer()` returns full `AnswerResult`s with steps whose `data` keys are listed in M5's contract additions. M3 provides `save_upload(name, data, roles) -> SourceItem` (`kmu_rag/ingestion/uploads.py`) and `get_sync_service()`. M2's compose file has a `phoenix` service (image `arizephoenix/phoenix`, port 6006).

**Contract additions (M6):**
- `kmu_rag/feedback.py`: `record(result, rating, comment="")`, `load() -> list[dict]`, plus `stats(rows) -> dict` with keys `total`, `up`, `down`, `up_share` (float | None), `by_route` (`{route: {"up": n, "down": n}}`). Rows are JSON lines in `var/feedback.jsonl` with keys `ts, answer_id, question, role, preset, route, runs, gave_up, latency_ms, rating, comment, answer, sources`.
- `kmu_rag/tracing.py`: `setup_tracing() -> bool`; internal `_instrument(endpoint)` (monkeypatchable). Phoenix project name `kmu-rag`. M8's eval runner should call `setup_tracing()` too so eval runs appear in Phoenix.
- `kmu_rag/ui/state.py`: `ensure_background_sync()` (st.cache_resource), `current_preset() -> PipelineConfig`, `resolve_file(source_id) -> Path | None`, `ROLE_LABELS`.
- Requires `streamlit>=1.45` (keyed containers render the CSS class `st-key-<key>`).
- **Playwright selectors for M9** (Streamlit puts `class="st-key-<key>"` on every keyed widget/container; `<id>` = `AnswerResult.id`, `<n>` = source index):

| Element | Selector |
|---|---|
| Navigation links | `[data-testid="stSidebarNav"] a[href$="/chat"]`, `…a[href$="/wissensbasis"]`, `…a[href$="/feedback"]` |
| Role radio (sidebar) | `.st-key-role` — options labelled `Mitarbeiter:in (User)` / `Manager:in` |
| Expert-mode toggle | `.st-key-expert_mode` |
| Preset select (only in expert mode) | `.st-key-preset` |
| Clear-chat button | `.st-key-clear_chat` |
| Chat input | `[data-testid="stChatInput"] textarea` (submit with Enter) |
| Any answer / the n-th answer | `[class*="st-key-answer_"]` (wait until count increases), `.st-key-answer_<id>` |
| Gave-up warning | `.st-key-answer_<id> [data-testid="stAlert"]` |
| Source list / one source card | `.st-key-sources_<id>`, `.st-key-source_<id>_<n>` |
| Entscheidungsweg (click `summary` to expand) | `.st-key-steps_<id> details summary` |
| Feedback | `.st-key-fb_comment_<id> input`, `.st-key-fb_up_<id> button`, `.st-key-fb_down_<id> button`, thanks message `.st-key-feedback_<id> [data-testid="stAlert"]` |
| Upload | `.st-key-upload input[type="file"]`, roles `.st-key-upload_roles`, submit `.st-key-upload_submit button` |
| Sync | `.st-key-sync_now button`, result `.st-key-sync_report`, last sync `.st-key-last_sync` |
| Indexed sources table | `.st-key-sources_table` |
| Feedback page | `.st-key-feedback_stats`, `.st-key-feedback_table` |

## File map

| File | Action | Responsibility |
|---|---|---|
| `app/kmu_rag/feedback.py` | Create | Feedback persistence + stats |
| `app/kmu_rag/tracing.py` | Create | Phoenix / OpenInference setup |
| `app/kmu_rag/ui/state.py` | Create | Cached background sync, preset/role helpers, file resolution |
| `app/kmu_rag/ui/components.py` | Create | Answer, source cards, Entscheidungsweg, feedback widgets |
| `app/kmu_rag/ui/views/__init__.py` | Create | package marker |
| `app/kmu_rag/ui/views/chat.py` | Create | Chat page |
| `app/kmu_rag/ui/views/knowledge.py` | Create | Wissensbasis page |
| `app/kmu_rag/ui/views/feedback_view.py` | Create | Feedback page |
| `app/kmu_rag/ui/streamlit_app.py` | Replace | Entry point: page config, sidebar, navigation |
| `tests/test_feedback.py` | Create | Feedback module |
| `tests/test_tracing.py` | Create | Tracing idempotency / off switch |
| `tests/ui/__init__.py`, `tests/ui/test_app.py` | Create | Streamlit AppTest smoke tests |
| `docker-compose.yml` | Modify | `app` → Phoenix env + depends_on |
| `Dockerfile` | Modify | CMD → new entry point |
| `app/agent/agent_ui.py`, `app/agent/chat_history.json` | Delete | Legacy UI |

---

### Task 1: Dependencies

**Files:** `pyproject.toml`, `uv.lock`

- [ ] **Step 1: Add packages**

Run:
```bash
cd /home/clemi/mci/mci-rag-fork
uv add "streamlit>=1.45" arize-phoenix-otel openinference-instrumentation-langchain
```
Expected: exits 0; `uv run python -c "import streamlit, phoenix.otel, openinference.instrumentation.langchain; print(streamlit.__version__)"` prints a version `>= 1.45`.

- [ ] **Step 2: Commit**

```bash
git add pyproject.toml uv.lock
git commit -m "chore: add streamlit>=1.45 and phoenix tracing packages

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Feedback module

**Files:**
- Create: `app/kmu_rag/feedback.py`
- Test: `tests/test_feedback.py`

- [ ] **Step 1: Write the failing test**

`tests/test_feedback.py`:
```python
import pytest

from kmu_rag import feedback
from kmu_rag.settings import get_settings
from kmu_rag.types import AnswerResult, Source


@pytest.fixture(autouse=True)
def tmp_var(tmp_path, monkeypatch):
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    get_settings.cache_clear()
    yield tmp_path / "var"
    get_settings.cache_clear()


def make_result(route="internal", answer_id="a" * 32) -> AnswerResult:
    return AnswerResult(
        id=answer_id, question="Wie viele Krankentage?", role="user", config_name="S2",
        answer="10 Tage [1]", route=route, route_reason="Regel", runs=1, gave_up=False,
        latency_ms=1234, steps=[],
        sources=[Source(index=1, source_id="file:hr.pdf", type="pdf", title="hr.pdf", url=None,
                        snippet="...", access_roles=["manager", "user"])])


def test_record_and_load(tmp_var):
    feedback.record(make_result(), "up", "  sehr hilfreich ")
    rows = feedback.load()
    assert len(rows) == 1
    row = rows[0]
    assert row["rating"] == "up" and row["comment"] == "sehr hilfreich"
    assert row["answer_id"] == "a" * 32 and row["preset"] == "S2" and row["route"] == "internal"
    assert row["sources"] == ["file:hr.pdf"] and row["latency_ms"] == 1234
    assert (tmp_var / "feedback.jsonl").exists()


def test_invalid_rating():
    with pytest.raises(ValueError):
        feedback.record(make_result(), "meh")


def test_load_skips_corrupt_lines(tmp_var):
    tmp_var.mkdir(parents=True)
    (tmp_var / "feedback.jsonl").write_text('{"rating": "up", "route": "web"}\nnot json\n\n', encoding="utf-8")
    assert feedback.load() == [{"rating": "up", "route": "web"}]


def test_load_missing_file():
    assert feedback.load() == []


def test_stats():
    feedback.record(make_result("internal"), "up")
    feedback.record(make_result("internal"), "down")
    feedback.record(make_result("data"), "up")
    s = feedback.stats(feedback.load())
    assert (s["total"], s["up"], s["down"]) == (3, 2, 1)
    assert s["up_share"] == pytest.approx(2 / 3)
    assert s["by_route"] == {"internal": {"up": 1, "down": 1}, "data": {"up": 1, "down": 0}}
    assert feedback.stats([])["up_share"] is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_feedback.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.feedback'`.

- [ ] **Step 3: Implement**

`app/kmu_rag/feedback.py`:
```python
"""User feedback (thumbs up/down + comment) per answer, stored as JSON lines in var/."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from kmu_rag.settings import get_settings
from kmu_rag.types import AnswerResult

_lock = threading.Lock()


def _path() -> Path:
    return get_settings().var_dir / "feedback.jsonl"


def record(result: AnswerResult, rating: Literal["up", "down"], comment: str = "") -> None:
    if rating not in ("up", "down"):
        raise ValueError(f"rating must be 'up' or 'down', got {rating!r}")
    row = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "answer_id": result.id,
        "question": result.question,
        "role": result.role,
        "preset": result.config_name,
        "route": result.route,
        "runs": result.runs,
        "gave_up": result.gave_up,
        "latency_ms": result.latency_ms,
        "rating": rating,
        "comment": comment.strip(),
        "answer": result.answer,
        "sources": [s.source_id for s in result.sources],
    }
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock, path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def load() -> list[dict]:
    path = _path()
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def stats(rows: list[dict]) -> dict:
    up = sum(r.get("rating") == "up" for r in rows)
    down = sum(r.get("rating") == "down" for r in rows)
    by_route: dict[str, dict[str, int]] = {}
    for r in rows:
        bucket = by_route.setdefault(r.get("route", "unbekannt"), {"up": 0, "down": 0})
        if r.get("rating") in bucket:
            bucket[r["rating"]] += 1
    total = len(rows)
    return {"total": total, "up": up, "down": down,
            "up_share": (up / total) if total else None, "by_route": by_route}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_feedback.py -q`
Expected: `5 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/feedback.py tests/test_feedback.py
git commit -m "feat: feedback persistence and statistics

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Phoenix tracing

**Files:**
- Create: `app/kmu_rag/tracing.py`
- Test: `tests/test_tracing.py`

- [ ] **Step 1: Write the failing test**

`tests/test_tracing.py`:
```python
import pytest

from kmu_rag import tracing
from kmu_rag.settings import get_settings


@pytest.fixture(autouse=True)
def reset(monkeypatch):
    monkeypatch.setattr(tracing, "_done", False)
    yield
    get_settings.cache_clear()


def set_endpoint(monkeypatch, value):
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", value)
    get_settings.cache_clear()


def test_disabled_without_endpoint(monkeypatch):
    set_endpoint(monkeypatch, "")
    calls = []
    monkeypatch.setattr(tracing, "_instrument", lambda endpoint: calls.append(endpoint))
    assert tracing.setup_tracing() is False
    assert calls == []


def test_idempotent(monkeypatch):
    set_endpoint(monkeypatch, "http://phoenix:6006")
    calls = []
    monkeypatch.setattr(tracing, "_instrument", lambda endpoint: calls.append(endpoint))
    assert tracing.setup_tracing() is True
    assert tracing.setup_tracing() is True
    assert calls == ["http://phoenix:6006"]


def test_failure_is_swallowed(monkeypatch):
    set_endpoint(monkeypatch, "http://phoenix:6006")

    def boom(endpoint):
        raise RuntimeError("no collector")

    monkeypatch.setattr(tracing, "_instrument", boom)
    assert tracing.setup_tracing() is False


def test_trace_url():
    assert tracing.trace_url("http://phoenix:6006") == "http://phoenix:6006/v1/traces"
    assert tracing.trace_url("http://phoenix:6006/v1/traces") == "http://phoenix:6006/v1/traces"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_tracing.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

`app/kmu_rag/tracing.py`:
```python
"""Self-hosted Arize Phoenix tracing (replaces the LangSmith cloud from the Zwischenbericht).

All LangChain/LangGraph calls are exported via OpenTelemetry to the local Phoenix container,
so traces (agent decisions, prompts, per-step latency) never leave the company network.
"""
from __future__ import annotations

import logging
import threading

from kmu_rag.settings import get_settings

log = logging.getLogger(__name__)
PROJECT_NAME = "kmu-rag"
_done = False
_lock = threading.Lock()


def trace_url(endpoint: str) -> str:
    url = endpoint.rstrip("/")
    return url if url.endswith("/v1/traces") else f"{url}/v1/traces"


def _instrument(endpoint: str) -> None:
    from openinference.instrumentation.langchain import LangChainInstrumentor
    from phoenix.otel import register

    tracer_provider = register(project_name=PROJECT_NAME, endpoint=trace_url(endpoint), batch=True)
    LangChainInstrumentor().instrument(tracer_provider=tracer_provider)


def setup_tracing() -> bool:
    global _done
    endpoint = get_settings().phoenix_endpoint
    if not endpoint:
        return False
    with _lock:
        if _done:
            return True
        try:
            _instrument(endpoint)
        except Exception as exc:  # tracing must never break the app
            log.warning("Phoenix tracing disabled: %s", exc)
            return False
        _done = True
        return True
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_tracing.py -q`
Expected: `4 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/tracing.py tests/test_tracing.py
git commit -m "feat: self-hosted Phoenix tracing via OpenInference

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: UI state helpers and components

**Files:**
- Create: `app/kmu_rag/ui/state.py`, `app/kmu_rag/ui/components.py`
- Test: `tests/ui/__init__.py`, `tests/ui/test_state.py`

- [ ] **Step 1: Write the failing test (pure helpers only)**

`tests/ui/__init__.py`: empty.

`tests/ui/test_state.py`:
```python
from kmu_rag.settings import get_settings
from kmu_rag.ui import state


def test_resolve_file_finds_documents_and_uploads(tmp_path, monkeypatch):
    (tmp_path / "documents").mkdir()
    (tmp_path / "uploads").mkdir()
    (tmp_path / "documents" / "a.pdf").write_bytes(b"%PDF")
    (tmp_path / "uploads" / "b.txt").write_text("x")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        assert state.resolve_file("file:a.pdf") == tmp_path / "documents" / "a.pdf"
        assert state.resolve_file("file:b.txt") == tmp_path / "uploads" / "b.txt"
        assert state.resolve_file("file:missing.pdf") is None
        assert state.resolve_file("mail:INBOX/1") is None
        assert state.resolve_file("file:../secret") is None
    finally:
        get_settings.cache_clear()


def test_role_label_and_badge():
    assert state.ROLE_LABELS == {"user": "Mitarbeiter:in (User)", "manager": "Manager:in"}
    assert state.role_badge(["manager"]) == "🔒 nur Manager"
    assert state.role_badge(["manager", "user"]) == "👥 alle Rollen"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/ui/test_state.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.ui.state'`.

- [ ] **Step 3: Implement `state.py`**

`app/kmu_rag/ui/state.py`:
```python
"""Shared UI state: background sync (started once per server), preset and role helpers."""
from __future__ import annotations

import logging
from pathlib import Path

import streamlit as st

from kmu_rag import config as cfgmod
from kmu_rag.config import PipelineConfig, get_preset
from kmu_rag.ingestion.store import get_store
from kmu_rag.ingestion.sync import get_sync_service, sync_index
from kmu_rag.settings import get_settings

log = logging.getLogger(__name__)

ROLE_LABELS = {"user": "Mitarbeiter:in (User)", "manager": "Manager:in"}


def role_badge(access_roles: list[str]) -> str:
    return "🔒 nur Manager" if set(access_roles) == {"manager"} else "👥 alle Rollen"


@st.cache_resource(show_spinner="Wissensbasis wird vorbereitet …")
def ensure_background_sync():
    """Index the default preset on first start (if empty), then start the 5-minute sync thread."""
    key = get_preset(cfgmod.DEFAULT_PRESET).index_key()
    if get_store(key).is_empty():
        log.info("Index %s empty – running initial sync", key)
        sync_index(key)
    service = get_sync_service()
    service.start_background(get_settings().sync_interval_s)
    return service


def current_preset() -> PipelineConfig:
    if st.session_state.get("expert_mode"):
        return get_preset(st.session_state.get("preset", cfgmod.DEFAULT_PRESET))
    return get_preset(cfgmod.DEFAULT_PRESET)


def resolve_file(source_id: str) -> Path | None:
    if not source_id.startswith("file:"):
        return None
    name = source_id.removeprefix("file:")
    if Path(name).name != name:  # no path traversal
        return None
    data_dir = get_settings().data_dir
    for folder in ("documents", "uploads"):
        candidate = data_dir / folder / name
        if candidate.is_file():
            return candidate
    return None
```

- [ ] **Step 4: Implement `components.py`**

`app/kmu_rag/ui/components.py`:
```python
"""Rendering of one answer: text, source cards, Entscheidungsweg, feedback."""
from __future__ import annotations

import streamlit as st

from kmu_rag import feedback
from kmu_rag.types import AnswerResult, Source, Step
from kmu_rag.ui.state import resolve_file, role_badge

TYPE_ICONS = {"pdf": "📄", "text": "📝", "csv": "📊", "sql": "🗄️", "mail": "✉️", "chat": "💬", "web": "🌐"}
TYPE_LABELS = {"pdf": "Dokument", "text": "Dokument", "csv": "CSV-Daten", "sql": "Datenbank",
               "mail": "E-Mail", "chat": "Chat", "web": "Web"}
ROUTE_LABELS = {"internal": "Interne Wissensbasis", "data": "Datenanalyse", "web": "Websuche",
                "none": "keine"}
STEP_LABELS = {"route": "Manager-Agent", "retrieve": "Internal-Retrieval-Agent", "grade": "Relevanzprüfung",
               "data_analysis": "Data-Analysis-Agent", "web_search": "Web-Search-Agent",
               "generate": "Antwortgenerierung", "reflect": "Reflektor-Agent", "rewrite": "Umformulierung",
               "give_up": "Abbruch", "legacy_grade": "Prüfung (Prototyp)"}
CHECK = {True: "✅", False: "❌"}


def render_answer(result: AnswerResult) -> None:
    with st.container(key=f"answer_{result.id}"):
        st.markdown(result.answer)
        if result.gave_up:
            st.warning("Der Reflektor-Agent konnte nach drei Durchläufen keine ausreichend belegte "
                       "Antwort finden.")
        st.caption(f"Route: {ROUTE_LABELS.get(result.route, result.route)} · "
                   f"Durchläufe: {result.runs} · Antwortzeit: {result.latency_ms / 1000:.1f} s · "
                   f"Preset: {result.config_name}")
        render_sources(result)
        render_steps(result)
        render_feedback(result)


def _render_source_card(result: AnswerResult, source: Source) -> None:
    with st.container(border=True, key=f"source_{result.id}_{source.index}"):
        icon = TYPE_ICONS.get(source.type, "📄")
        st.markdown(f"**[{source.index}] {icon} {source.title}**  \n"
                    f"{TYPE_LABELS.get(source.type, source.type)} · {role_badge(source.access_roles)}"
                    + (f" · Score {source.score:.3f}" if source.score is not None else ""))
        st.caption(source.snippet)
        tags = [f"`{label}: {value}`" for label, values in source.entities.items() for value in values[:3]]
        if tags:
            st.markdown(" ".join(tags[:8]))
        if source.url:
            st.markdown(f"[Original öffnen ↗]({source.url})")
        else:
            path = resolve_file(source.source_id)
            if path is not None:
                st.download_button("Datei herunterladen", data=path.read_bytes(), file_name=path.name,
                                   key=f"dl_{result.id}_{source.index}")


def render_sources(result: AnswerResult) -> None:
    with st.container(key=f"sources_{result.id}"):
        with st.expander(f"Quellen ({len(result.sources)})", expanded=bool(result.sources)):
            if not result.sources:
                st.caption("Keine Quellen verwendet.")
            for source in result.sources:
                _render_source_card(result, source)


def _step_line(i: int, step: Step) -> str:
    label = STEP_LABELS.get(step.name, step.name)
    line = f"**{i}. {label}** – {step.detail} _({step.ms} ms)_"
    if step.name == "reflect":
        d = step.data
        line += (f"  \n  belegt {CHECK[bool(d.get('grounded'))]} · relevant {CHECK[bool(d.get('relevant'))]}"
                 f" · vollständig {CHECK[bool(d.get('complete'))]}")
    if step.name == "data_analysis" and step.data.get("code"):
        line += f"  \n  ```\n  {step.data['code']}\n  ```"
    return line


def render_steps(result: AnswerResult) -> None:
    with st.container(key=f"steps_{result.id}"):
        with st.expander("Entscheidungsweg", expanded=False):
            st.markdown(f"**Route:** {ROUTE_LABELS.get(result.route, result.route)}"
                        + (f" – {result.route_reason}" if result.route_reason else ""))
            for i, step in enumerate(result.steps, start=1):
                st.markdown(_step_line(i, step))
            total = sum(s.ms for s in result.steps)
            st.caption(f"Summe der Schritte: {total} ms · Gesamtlatenz: {result.latency_ms} ms")


def render_feedback(result: AnswerResult) -> None:
    given = st.session_state.setdefault("feedback_given", {})
    with st.container(key=f"feedback_{result.id}"):
        if result.id in given:
            st.success(f"Danke für Ihr Feedback ({'👍' if given[result.id] == 'up' else '👎'})")
            return
        comment_col, up_col, down_col = st.columns([6, 1, 1])
        comment = comment_col.text_input("Kommentar (optional)", key=f"fb_comment_{result.id}",
                                         label_visibility="collapsed",
                                         placeholder="Kommentar zur Antwort (optional)")
        for col, rating, label in ((up_col, "up", "👍"), (down_col, "down", "👎")):
            if col.button(label, key=f"fb_{rating}_{result.id}", use_container_width=True):
                feedback.record(result, rating, comment)
                given[result.id] = rating
                st.rerun()
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/ui/test_state.py -q`
Expected: `2 passed`.

- [ ] **Step 6: Commit**

```bash
git add app/kmu_rag/ui/state.py app/kmu_rag/ui/components.py tests/ui
git commit -m "feat: UI state helpers and answer components (sources, Entscheidungsweg, feedback)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Pages and entry point

**Files:**
- Create: `app/kmu_rag/ui/views/__init__.py`, `app/kmu_rag/ui/views/chat.py`, `app/kmu_rag/ui/views/knowledge.py`, `app/kmu_rag/ui/views/feedback_view.py`
- Replace: `app/kmu_rag/ui/streamlit_app.py`
- Test: `tests/ui/test_app.py`

- [ ] **Step 1: Write the failing AppTest smoke tests**

`tests/ui/test_app.py`:
```python
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from kmu_rag.settings import get_settings
from kmu_rag.types import AnswerResult, Source, Step

APP = str(Path(__file__).resolve().parents[2] / "app" / "kmu_rag" / "ui" / "streamlit_app.py")


def fake_result(question, role, config) -> AnswerResult:
    return AnswerResult(
        id="f" * 32, question=question, role=role, config_name=config.name,
        answer="Testantwort [1]", route="internal", route_reason="Regel: Test", runs=1, gave_up=False,
        latency_ms=42,
        sources=[Source(index=1, source_id="mail:HR/1", type="mail", title="Krankmeldung",
                        url="http://localhost:8081/?_task=mail", snippet="Attest ab Tag 3",
                        access_roles=["manager", "user"], entities={"DATE": ["3 Tage"]})],
        steps=[Step(name="route", detail="Manager-Agent (Regel): Interne Wissensbasis", ms=1),
               Step(name="reflect", detail="Reflektor-Agent (Durchlauf 1): Antwort akzeptiert", ms=5,
                    data={"grounded": True, "relevant": True, "complete": True, "ok": True})])


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "")
    get_settings.cache_clear()
    monkeypatch.setattr("kmu_rag.ui.state.ensure_background_sync", lambda: None)
    calls = []

    def fake_answer(question, role="user", config=None):
        calls.append((question, role, config.name))
        return fake_result(question, role, config)

    monkeypatch.setattr("kmu_rag.ui.views.chat.answer", fake_answer)
    yield calls
    get_settings.cache_clear()


def test_chat_renders_answer_and_records_feedback(isolated, tmp_path):
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception
    at.chat_input[0].set_value("Wie viele Krankentage?").run()
    assert not at.exception
    assert isolated == [("Wie viele Krankentage?", "user", "S2")]
    assert any("Testantwort [1]" in m.value for m in at.markdown)
    at.button(key="fb_up_" + "f" * 32).click().run()
    assert (tmp_path / "var" / "feedback.jsonl").exists()


def test_role_switch_is_passed_to_answer(isolated):
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    at.radio(key="role").set_value("manager").run()
    at.chat_input[0].set_value("Umsatz?").run()
    assert isolated[-1][1] == "manager"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/ui/test_app.py -q`
Expected: FAIL (M1's minimal app has no `role` radio / `views.chat` module).

- [ ] **Step 3: Implement the chat page**

`app/kmu_rag/ui/views/__init__.py`: empty.

`app/kmu_rag/ui/views/chat.py`:
```python
"""Chat page: questions go through answer(); every answer shows sources, Entscheidungsweg, feedback."""
from __future__ import annotations

import logging

import streamlit as st

from kmu_rag.answer import answer
from kmu_rag.ui.components import render_answer
from kmu_rag.ui.state import ROLE_LABELS, current_preset

log = logging.getLogger(__name__)


def render() -> None:
    st.title("💬 Wissensassistent")
    role = st.session_state.get("role", "user")
    preset = current_preset()
    st.caption(f"Angemeldet als **{ROLE_LABELS[role]}** · Preset **{preset.name}** · "
               "alle Daten bleiben im lokalen Netzwerk")
    messages = st.session_state.setdefault("messages", [])
    for message in messages:
        with st.chat_message(message["role"]):
            if message["role"] == "user":
                st.markdown(message["content"])
            else:
                render_answer(message["result"])

    question = st.chat_input("Frage an die Wissensbasis …", key="chat_input")
    if not question:
        return
    messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Die Agenten arbeiten …"):
            try:
                result = answer(question, role=role, config=preset)
            except Exception as exc:  # show the error instead of a blank page
                log.exception("answer() failed")
                st.error(f"Bei der Verarbeitung ist ein Fehler aufgetreten: {exc}")
                return
    messages.append({"role": "assistant", "result": result})
    st.rerun()
```

- [ ] **Step 4: Implement the knowledge page**

`app/kmu_rag/ui/views/knowledge.py`:
```python
"""Wissensbasis page: upload with role selection, manual sync with diff summary, indexed sources."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime

import pandas as pd
import streamlit as st

from kmu_rag.ingestion.store import get_store
from kmu_rag.ingestion.sync import get_sync_service
from kmu_rag.ingestion.uploads import save_upload
from kmu_rag.settings import get_settings
from kmu_rag.types import ROLES
from kmu_rag.ui.components import TYPE_ICONS, TYPE_LABELS
from kmu_rag.ui.state import ROLE_LABELS, current_preset, role_badge


def _run_sync() -> None:
    with st.spinner("Synchronisiere Quellen und aktualisiere Embeddings …"):
        st.session_state["sync_reports"] = get_sync_service().run_now()
        st.session_state["sync_at"] = datetime.now()


def _last_index_write(index_key: str) -> datetime | None:
    folder = get_settings().var_dir / "index" / index_key
    files = [p for p in folder.glob("*") if p.is_file()] if folder.exists() else []
    return datetime.fromtimestamp(max(p.stat().st_mtime for p in files)) if files else None


def _render_reports() -> None:
    with st.container(key="sync_report"):
        reports = st.session_state.get("sync_reports")
        if not reports:
            return
        st.markdown(f"**Ergebnis der Synchronisation ({st.session_state['sync_at']:%H:%M:%S})**")
        for r in reports:
            st.markdown(f"Index `{r.index_key}`: **{len(r.added)}** neu · **{len(r.updated)}** geändert · "
                        f"**{len(r.removed)}** entfernt · {r.chunks} Abschnitte · {r.ms} ms")
            for label, ids in (("➕ neu", r.added), ("✏️ geändert", r.updated), ("➖ entfernt", r.removed)):
                if ids:
                    st.caption(f"{label}: " + ", ".join(ids[:15]) + (" …" if len(ids) > 15 else ""))


def _sources_table(index_key: str) -> pd.DataFrame:
    grouped: dict[str, dict] = defaultdict(lambda: {"Abschnitte": 0})
    for doc in get_store(index_key).all_docs():
        md = doc.metadata
        row = grouped[md["source_id"]]
        row.update({"Typ": f"{TYPE_ICONS.get(md['source_type'], '')} {TYPE_LABELS.get(md['source_type'], '')}",
                    "Titel": md.get("title", ""), "Zugriff": role_badge(md.get("access_roles", [])),
                    "Quelle": md["source_id"]})
        row["Abschnitte"] += 1
    columns = ["Typ", "Titel", "Zugriff", "Abschnitte", "Quelle"]
    return pd.DataFrame(list(grouped.values()), columns=columns).sort_values(["Typ", "Titel"])


def render() -> None:
    st.title("📚 Wissensbasis")
    index_key = current_preset().index_key()
    upload_col, sync_col = st.columns(2, gap="large")

    with upload_col:
        st.subheader("Dokument hochladen")
        file = st.file_uploader("PDF, TXT, Markdown oder Word", type=["pdf", "txt", "md", "docx"],
                                key="upload")
        roles = st.multiselect("Zugriff für Rollen", list(ROLES), default=list(ROLES),
                               format_func=lambda r: ROLE_LABELS[r], key="upload_roles")
        if st.button("Hochladen & indexieren", key="upload_submit", type="primary",
                     disabled=file is None or not roles):
            item = save_upload(file.name, file.getvalue(), roles)
            _run_sync()
            st.success(f"„{item.title}“ wurde hochgeladen und automatisch indexiert.")

    with sync_col:
        st.subheader("Synchronisation")
        st.caption(f"Automatisch alle {get_settings().sync_interval_s // 60} Minuten; erkennt neue, "
                   "geänderte und gelöschte Dokumente, E-Mails und Chat-Nachrichten.")
        if st.button("🔄 Jetzt synchronisieren", key="sync_now"):
            _run_sync()
        last = _last_index_write(index_key)
        with st.container(key="last_sync"):
            st.caption("Letzte Index-Aktualisierung: " + (f"{last:%d.%m.%Y %H:%M:%S}" if last else "–"))

    _render_reports()

    st.subheader(f"Indexierte Quellen (Index `{index_key}`)")
    with st.container(key="sources_table"):
        table = _sources_table(index_key)
        st.caption(f"{len(table)} Quellen · {int(table['Abschnitte'].sum()) if len(table) else 0} Abschnitte")
        st.dataframe(table, hide_index=True, use_container_width=True)
```

- [ ] **Step 5: Implement the feedback page**

`app/kmu_rag/ui/views/feedback_view.py`:
```python
"""Feedback page: statistics over all ratings and the list of comments."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from kmu_rag import feedback
from kmu_rag.ui.components import ROUTE_LABELS


def render() -> None:
    st.title("👍 Feedback")
    rows = feedback.load()
    s = feedback.stats(rows)
    with st.container(key="feedback_stats"):
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Bewertungen", s["total"])
        c2.metric("👍 hilfreich", s["up"])
        c3.metric("👎 nicht hilfreich", s["down"])
        c4.metric("Zustimmung", f"{s['up_share']:.0%}" if s["up_share"] is not None else "–")
        if s["by_route"]:
            chart = pd.DataFrame(
                [{"Route": ROUTE_LABELS.get(route, route), "👍": v["up"], "👎": v["down"]}
                 for route, v in s["by_route"].items()]).set_index("Route")
            st.bar_chart(chart, stack=False)
    with st.container(key="feedback_table"):
        if not rows:
            st.info("Noch kein Feedback vorhanden.")
            return
        table = pd.DataFrame(rows)[["ts", "rating", "role", "route", "preset", "question", "comment"]]
        table["rating"] = table["rating"].map({"up": "👍", "down": "👎"})
        st.dataframe(table.sort_values("ts", ascending=False), hide_index=True, use_container_width=True)
```

- [ ] **Step 6: Implement the entry point**

Replace `app/kmu_rag/ui/streamlit_app.py`:
```python
"""Streamlit entry point: uv run streamlit run app/kmu_rag/ui/streamlit_app.py"""
from __future__ import annotations

import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[2]  # .../app
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

import streamlit as st  # noqa: E402

from kmu_rag import config as cfgmod  # noqa: E402
from kmu_rag.config import PRESETS  # noqa: E402
from kmu_rag.tracing import setup_tracing  # noqa: E402
from kmu_rag.types import ROLES  # noqa: E402
from kmu_rag.ui import state  # noqa: E402
from kmu_rag.ui.views import chat, feedback_view, knowledge  # noqa: E402

st.set_page_config(page_title="KMU-Wissensassistent", page_icon="💡", layout="wide")
setup_tracing()
state.ensure_background_sync()


def _clear_chat() -> None:
    st.session_state["messages"] = []
    st.session_state["feedback_given"] = {}


with st.sidebar:
    st.radio("Rolle", list(ROLES)[::-1], format_func=lambda r: state.ROLE_LABELS[r], key="role",
             on_change=_clear_chat, help="Bestimmt, auf welche Dokumente die Agenten zugreifen dürfen.")
    st.toggle("Expertenmodus", key="expert_mode", help="Erlaubt die Auswahl einer Pipeline-Konfiguration.")
    if st.session_state.get("expert_mode"):
        names = list(PRESETS)
        st.selectbox("Pipeline-Preset", names, index=names.index(cfgmod.DEFAULT_PRESET), key="preset",
                     help="R0–R4: Retrieval-Ablation · S0: Prototyp (Zwischenbericht) · "
                          "S1: Agenten ohne Reflektor · S2: vollständiges System")
    st.button("Chat leeren", key="clear_chat", on_click=_clear_chat)

page = st.navigation([
    st.Page(chat.render, title="Chat", icon="💬", url_path="chat", default=True),
    st.Page(knowledge.render, title="Wissensbasis", icon="📚", url_path="wissensbasis"),
    st.Page(feedback_view.render, title="Feedback", icon="👍", url_path="feedback"),
])
page.run()
```

`list(ROLES)[::-1]` puts `user` first (default selection) since `ROLES == ("manager", "user")`.

- [ ] **Step 7: Run tests to verify they pass**

Run: `uv run pytest tests/ui -q`
Expected: `4 passed`. If `AppTest` cannot drive `st.navigation` in the installed Streamlit version (error mentions pages/navigation), upgrade with `uv add "streamlit>=1.45"` (already pinned) and re-run; do not drop the tests.

- [ ] **Step 8: Run the full suite**

Run: `uv run pytest -q`
Expected: all pass.

- [ ] **Step 9: Commit**

```bash
git add app/kmu_rag/ui tests/ui
git commit -m "feat: multipage UI with chat, knowledge base and feedback pages

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Docker wiring and legacy removal

**Files:**
- Modify: `docker-compose.yml`, `Dockerfile`
- Delete: `app/agent/agent_ui.py`, `app/agent/chat_history.json`

- [ ] **Step 1: Wire Phoenix into the app service**

Run: `grep -n "phoenix\|PHOENIX" docker-compose.yml`
Expected: a `phoenix:` service from M2. In the `app:` service make sure these entries exist (add the missing ones; keep everything else M2 wrote):
```yaml
    environment:
      - PHOENIX_COLLECTOR_ENDPOINT=http://phoenix:6006
    depends_on:
      phoenix:
        condition: service_started
```
If `depends_on` already exists as a mapping, add only the `phoenix:` entry under it. Remove any volume line that mounts `./app/agent/chat_history.json` (legacy).

Verify: `docker compose config | grep -A2 PHOENIX_COLLECTOR_ENDPOINT`
Expected: `PHOENIX_COLLECTOR_ENDPOINT: http://phoenix:6006` under the `app` service.

- [ ] **Step 2: Point the Docker image at the new entry point**

Run: `grep -n "CMD" Dockerfile`
Expected: the CMD M2 wrote. Keep its launcher prefix (e.g. `/app/.venv/bin/streamlit` or `uv run --no-sync streamlit`) and replace only the script path and flags so that it reads, for a venv-based image:
```dockerfile
CMD ["/app/.venv/bin/streamlit", "run", "app/kmu_rag/ui/streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501"]
```
Verify: `grep -n "agent_ui" Dockerfile docker-compose.yml Makefile` prints nothing.

- [ ] **Step 3: Delete the legacy UI**

Run:
```bash
git rm app/agent/agent_ui.py app/agent/chat_history.json
grep -rn "agent_ui\|chat_history.json" --include=*.py --include=*.yml --include=Makefile --include=Dockerfile . | grep -v docs/
```
Expected: `git rm` succeeds; grep prints nothing. (Leave `app/agent/faiss_*`, `db_helper.py`, notebooks — M8/M9 decide about the remaining legacy files.)

- [ ] **Step 4: Rebuild and start the stack**

Run:
```bash
docker compose build app && make up && docker compose ps
```
Expected: `app`, `phoenix`, `ollama`, `greenmail`, `roundcube`, `mattermost`, `searxng` are `running`; `curl -s localhost:8501/_stcore/health` prints `ok`.

- [ ] **Step 5: Commit**

```bash
git add docker-compose.yml Dockerfile
git commit -m "chore: run new Streamlit UI in Docker, wire Phoenix, remove legacy UI

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Manual end-to-end verification (records what M9 will screenshot)

**Files:** none (verification only; note results in `STATE.md` at the checkpoint)

- [ ] **Step 1: Chat as user** — open `http://localhost:8501`, role `Mitarbeiter:in (User)`, ask `How many sick days do employees get per year?`.
Expected: answer with `[n]` citations; "Quellen" expander lists `HRPolicies_ElectricInc.pdf` with a "Datei herunterladen" button and `👥 alle Rollen` badge; "Entscheidungsweg" shows Manager → Retrieval → Relevanzprüfung → Antwortgenerierung → Reflektor with ms values and ✅/❌ per criterion.

- [ ] **Step 2: RBAC** — as user ask a manager-only question (e.g. about the Report 2025 figures or a `#management` chat topic), then switch to `Manager:in` and ask again.
Expected: user answer has no manager-only source (no `🔒 nur Manager` card) and says the information is unavailable / gives the refusal; manager answer cites the `🔒 nur Manager` source.

- [ ] **Step 3: Data and web routes** — ask `Wie hoch ist der Gesamtumsatz pro Produktkategorie?` and `Wie ist das Wetter heute in Innsbruck?`.
Expected: first shows route "Datenanalyse" with the generated pandas code in the Entscheidungsweg and a `📊 CSV-Daten` source; second shows route "Websuche" with `🌐` sources linking out (needs internet).

- [ ] **Step 4: Mail/chat links** — ask a question answered by a seeded mail and one by a Mattermost thread.
Expected: source cards with "Original öffnen ↗" links that open Roundcube (`localhost:8081`) and Mattermost (`localhost:8065`) at the right message.

- [ ] **Step 5: Feedback** — rate one answer 👍 with a comment, another 👎.
Expected: "Danke für Ihr Feedback" replaces the buttons; `tail -2 var/feedback.jsonl` (or inside the container `docker compose exec app tail -2 var/feedback.jsonl`) shows both rows; the Feedback page shows 2 ratings, 50 % Zustimmung and the bar chart.

- [ ] **Step 6: Upload and sync** — on "Wissensbasis" upload a small `.txt` with a unique fact (e.g. `Der Firmenausflug 2026 findet am 12. Juni am Achensee statt.`) for role `Manager:in` only; then ask about it as manager and as user.
Expected: success message, sync report shows `1 neu`; the table lists the file with `🔒 nur Manager`; manager gets the answer citing the upload, user does not. Clicking "🔄 Jetzt synchronisieren" again shows `0 neu · 0 geändert · 0 entfernt`.

- [ ] **Step 7: Phoenix** — open `http://localhost:6006`, project `kmu-rag`.
Expected: one trace per question; expanding a trace shows the LangGraph nodes (manager, retrieve, grade, generate, reflect) with per-span latency and the prompts/LLM calls.

- [ ] **Step 8: Expert mode** — toggle "Expertenmodus", choose `S0`, ask the sick-days question.
Expected: caption shows `Preset S0`; Entscheidungsweg has no Manager step and shows "Prüfung (Prototyp)" instead of the Reflektor.

- [ ] **Step 9: Record outcomes** — if any step fails, fix it (with a test where the fix is in logic), re-run `uv run pytest -q`, commit with a `fix:` message, and repeat the step. Note anything that behaves differently from the expectation (e.g. LLM wording, latency) for the STATE.md checkpoint.

> **Milestone: UI and tracing** - state must be checkpointed here before continuing.
