# M5 — Agents: Manager, Data Analysis, Web Search, Reflector

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans. Read `00-index.md` (conventions + contracts) first. Steps use `- [ ]`.

**Goal:** Build the full LangGraph agent system from spec §2.3: a Manager Agent (rules first, then LLM), Internal Retrieval Agent (LLM document grading, web fallback), Data Analysis Agent (LLM-written pandas/SQL in a sandbox, role whitelist), Web Search Agent (SearXNG), generation with `[n]` citations, and a Reflector Agent that rewrites the query and restarts at the Manager (max. 3 runs, then the German refusal). S0 keeps HEAD's legacy grader loop. `DEFAULT_PRESET` becomes `"S2"`.

**Prerequisites:** M1–M4 complete (`retrieve()` final, presets incl. `legacy_grader`, `AccessPolicy`, `sources.yaml`, `data/structured/` with the CSVs + `electronic_inc.db`). SearXNG container from M2 must have the JSON output format enabled (`search.formats: [html, json]` in its `settings.yml`).

**Contract additions (M5):**
- `kmu_rag/agents/steps.py`: `StepTimer` (`.ms()`), `add_step(state, name, detail, timer, **data) -> list[Step]` (returns a new list; nodes return it under `"steps"`).
- `kmu_rag/agents/context.py`: `format_context(docs) -> str` — numbered `[n] <title>\n<text>` blocks in document order; `[n]` matches `Source.index`.
- `kmu_rag/agents/prompts.py`: all prompts. Each system prompt contains a unique uppercase marker used by tests: `ROUTER-AUFGABE`, `RELEVANZ-PRÜFUNG`, `ANTWORT-AUFGABE`, `REFLEKTOR-PRÜFUNG`, `UMFORMULIERUNG`, `DATENANALYSE-AUFGABE`, `HALLUZINATIONS-PRÜFUNG`, `ANTWORT-PRÜFUNG`.
- `manager.decide(question, config) -> tuple[route, reason, method]` with `method in {"rule", "llm"}`; `manager.Rule` dataclass; `RULES` tuple.
- `data_analysis.Dataset`, `data_analysis.catalog(role) -> list[Dataset]`, `data_analysis.run_analysis(question, role) -> AnalysisOutcome`.
- `sandbox.runner.check_select(sql) -> str | None` (error message or None).
- Step `data` keys the UI (M6) reads: `route` step → `{"route", "method"}`; `retrieve` → `{"sources": [source_id…]}`; `grade` → `{"kept", "total"}`; `data_analysis` → `{"ok", "dataset", "kind", "code", "attempts"}`; `web_search` → `{"results"}`; `generate` → `{"run", "context"}` (full context string; M8's judge reads it — M6 must not render it inline, only in a collapsed view if at all); `reflect` → `{"run", "grounded", "relevant", "complete", "reason", "ok"}`; `rewrite` → `{"query"}`; `give_up` → `{"runs"}`; `legacy_grade` → `{"grounded", "answered", "decision"}`.
- Data-route and web-route evidence is passed as `Document`s using the chunk metadata contract (`source_type` `csv`/`sql`/`web`; `chunk_id` `"<source_id>#analysis"` / `"web:<url>#0"`), so `answer()` turns every route into `Source`s uniformly.
- `build_graph(config)` is `lru_cache`d on the (frozen, hashable) config object.
- Tests use their own `ScriptedChat` (in `tests/agents/conftest.py`) installed via `kmu_rag.llm.set_chat_factory`; agents only ever call `chat.invoke(messages)`.

## File map

| File | Action | Responsibility |
|---|---|---|
| `app/kmu_rag/sandbox/__init__.py` | Create | package marker |
| `app/kmu_rag/sandbox/runner.py` | Create | `run_python`, `run_sql`, `check_select` |
| `app/kmu_rag/agents/steps.py` | Create | Step timing helpers |
| `app/kmu_rag/agents/context.py` | Create | Context formatting |
| `app/kmu_rag/agents/prompts.py` | Replace (M1 version) | All prompts |
| `app/kmu_rag/agents/state.py`, `app/kmu_rag/agents/single.py`, `tests/agents/test_single.py` | Delete (Task 7) | superseded M1 S0 graph |
| `app/kmu_rag/agents/manager.py` | Create | Rules + LLM router node |
| `app/kmu_rag/agents/retrieval_agent.py` | Create | retrieve + grade nodes, fallback decision |
| `app/kmu_rag/agents/web_search.py` | Create | SearXNG search + node |
| `app/kmu_rag/agents/data_analysis.py` | Create | Catalog, plan, sandbox run, repair, node |
| `app/kmu_rag/agents/generate.py` | Create | Answer generation node |
| `app/kmu_rag/agents/reflector.py` | Create | reflect / rewrite / give_up nodes, `REFUSAL_DE` |
| `app/kmu_rag/agents/legacy.py` | Create | S0 legacy grader node |
| `app/kmu_rag/agents/graph.py` | Replace | `GraphState`, `build_graph` |
| `app/kmu_rag/answer.py` | Replace | `answer()` final form |
| `app/kmu_rag/config.py` | Modify | `DEFAULT_PRESET = "S2"` |
| `tests/agents/__init__.py`, `tests/agents/conftest.py` | Create | `ScriptedChat`, fixtures |
| `tests/sandbox/__init__.py`, `tests/sandbox/test_runner.py` | Create | Sandbox limits |
| `tests/agents/test_manager.py` | Create | Routing rules |
| `tests/agents/test_data_analysis.py` | Create | Catalog/whitelist/repair |
| `tests/agents/test_web_search.py` | Create | SearXNG parsing, unreachable |
| `tests/agents/test_graph.py` | Create | Fallback, reflector loop, S0/S1 |
| `tests/test_answer.py` | Create | `AnswerResult` shape |

---

## Reconciliation with M1 (read before Task 1)

M1 built the S0 graph in `app/kmu_rag/agents/{state.py,prompts.py,single.py,graph.py}` with
`GraphState.steps: Annotated[list[Step], operator.add]` (nodes return only their *new* steps).
This milestone replaces that design: `graph.py` defines a plain `GraphState` whose `steps` is
overwritten, and every node returns the *full* list via `add_step(state, ...)`. Consequences:

- Task 2 **replaces** M1's `prompts.py` (keep any M1 prompt text you still need inside the new file;
  S0's legacy prompts move to `legacy.py`/`prompts.py` as written below).
- Task 7, after replacing `graph.py`, deletes `app/kmu_rag/agents/state.py`,
  `app/kmu_rag/agents/single.py` and `tests/agents/test_single.py`
  (`git rm`), then runs `grep -rn "agents.state\|agents.single\|build_single_graph" app tests` —
  expected: no output. Fix any remaining import (e.g. in `answer.py`, which Task 8 replaces anyway).
- Never mix the two step semantics: no M5 node may return only new steps.
- `tests/agents/__init__.py` already exists from M1; "Create" in the file map means "ensure exists".

### Task 1: Sandbox runner

**Files:**
- Create: `app/kmu_rag/sandbox/__init__.py`, `app/kmu_rag/sandbox/runner.py`
- Test: `tests/sandbox/__init__.py`, `tests/sandbox/test_runner.py`

- [ ] **Step 1: Write the failing test**

`tests/sandbox/__init__.py`: empty. (Ensure `tests/__init__.py` exists: `test -f tests/__init__.py || touch tests/__init__.py`.)

`tests/sandbox/test_runner.py`:
```python
import sqlite3

import pytest

from kmu_rag.sandbox.runner import check_select, run_python, run_sql


@pytest.fixture
def csv_file(tmp_path):
    p = tmp_path / "sales.csv"
    p.write_text("Category,Total\nA,10\nB,5\nA,7\n", encoding="utf-8")
    return p


@pytest.fixture
def db_file(tmp_path):
    p = tmp_path / "test.db"
    conn = sqlite3.connect(p)
    conn.execute("CREATE TABLE staff (id INTEGER, name TEXT, department TEXT)")
    conn.execute("CREATE TABLE customers (id INTEGER, name TEXT, country TEXT)")
    conn.executemany("INSERT INTO staff VALUES (?,?,?)", [(1, "Eve", "Sales"), (2, "Trent", "Finance")])
    conn.executemany("INSERT INTO customers VALUES (?,?,?)", [(1, "Acme", "AT"), (2, "Beta", "DE")])
    conn.commit()
    conn.close()
    return p


def test_python_computes_result(csv_file):
    res = run_python('result = df.groupby("Category")["Total"].sum()', {"sales.csv": csv_file})
    assert res.ok, res.error
    assert "A" in res.output and "17" in res.output


def test_python_named_frames(csv_file):
    res = run_python('result = int(dfs["sales.csv"]["Total"].max())', {"sales.csv": csv_file})
    assert res.ok and res.output == "10"


def test_python_requires_result(csv_file):
    res = run_python("x = 1", {"sales.csv": csv_file})
    assert not res.ok and "result" in res.error


def test_python_timeout(csv_file):
    res = run_python("while True:\n    pass", {"sales.csv": csv_file}, timeout_s=2)
    assert not res.ok and "Zeitlimit" in res.error


def test_python_write_blocked(csv_file, tmp_path):
    res = run_python('open("hack.txt", "w").write("x")\nresult = 1', {"sales.csv": csv_file})
    assert not res.ok and "PermissionError" in res.error


def test_python_network_blocked(csv_file):
    code = 'import socket\nsocket.create_connection(("1.1.1.1", 80), timeout=1)\nresult = 1'
    res = run_python(code, {"sales.csv": csv_file})
    assert not res.ok and "PermissionError" in res.error


def test_python_subprocess_blocked(csv_file):
    res = run_python("import subprocess\nresult = 1", {"sales.csv": csv_file})
    assert not res.ok


@pytest.mark.parametrize("sql", [
    "DELETE FROM staff",
    "SELECT 1; DROP TABLE staff",
    "UPDATE staff SET name='x'",
    "ATTACH DATABASE 'x.db' AS x",
    "PRAGMA table_info(staff)",
])
def test_check_select_rejects(sql):
    assert check_select(sql) is not None


def test_check_select_accepts_select_and_cte():
    assert check_select("SELECT * FROM staff;") is None
    assert check_select("WITH s AS (SELECT * FROM staff) SELECT count(*) FROM s") is None


def test_sql_select_ok(db_file):
    res = run_sql("SELECT department, count(*) AS n FROM staff GROUP BY department ORDER BY department",
                  db_file, allowed_tables={"staff"})
    assert res.ok, res.error
    assert "department | n" in res.output and "Finance | 1" in res.output


def test_sql_forbidden_table(db_file):
    res = run_sql("SELECT * FROM staff", db_file, allowed_tables={"customers"})
    assert not res.ok and "nicht erlaubt" in res.error and "staff" in res.error


def test_sql_non_select_rejected(db_file):
    res = run_sql("DELETE FROM staff", db_file, allowed_tables={"staff"})
    assert not res.ok and "SELECT" in res.error
    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT count(*) FROM staff").fetchone()[0] == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/sandbox -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.sandbox'`.

- [ ] **Step 3: Implement**

`app/kmu_rag/sandbox/__init__.py`: empty.

`app/kmu_rag/sandbox/runner.py`:
```python
"""Best-effort sandbox for LLM-generated analysis code.

Python runs in a separate interpreter (-I, stripped env, temp cwd, timeout) whose preamble
blocks sockets, file writes and process spawning. SQL runs on a read-only SQLite connection
with a SELECT-only check, a table authorizer and a progress-handler timeout.
This is defence in depth for a local prototype, not a security boundary.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SandboxResult:
    ok: bool
    output: str
    error: str | None


_PREAMBLE = r'''
import builtins, io, json, os, socket, sys

def _blocked(*args, **kwargs):
    raise PermissionError("In der Analyse-Sandbox nicht erlaubt")

class _NoSocket(socket.socket):
    def __init__(self, *args, **kwargs):
        _blocked()

socket.socket = _NoSocket
socket.create_connection = _blocked
_real_open = builtins.open

def _read_only_open(file, mode="r", *args, **kwargs):
    if any(flag in mode for flag in "wax+"):
        _blocked()
    return _real_open(file, mode, *args, **kwargs)

with _real_open(sys.argv[1], encoding="utf-8") as _f:
    _spec = json.load(_f)

import pandas as pd

builtins.open = _read_only_open
io.open = _read_only_open
for _name in ("system", "popen", "remove", "unlink", "rmdir", "rename", "replace",
              "mkdir", "makedirs", "execv", "execve", "fork", "kill"):
    if hasattr(os, _name):
        setattr(os, _name, _blocked)
for _mod in ("subprocess", "shutil", "multiprocessing", "ctypes"):
    sys.modules[_mod] = None

dfs = {name: pd.read_csv(path) for name, path in _spec["csv_paths"].items()}
df = next(iter(dfs.values())) if len(dfs) == 1 else None
_ns = {"pd": pd, "dfs": dfs, "df": df}
exec(compile(_spec["code"], "<analyse>", "exec"), _ns)
_result = _ns.get("result")
if _result is None:
    raise ValueError("Der Code muss eine Variable 'result' setzen.")
_text = _result.to_string(max_rows=50) if hasattr(_result, "to_string") else str(_result)
print(_text[:4000])
'''


def run_python(code: str, csv_paths: dict[str, Path], timeout_s: int = 20) -> SandboxResult:
    with tempfile.TemporaryDirectory(prefix="kmu-sandbox-") as tmp:
        script = Path(tmp) / "sandbox_main.py"
        script.write_text(_PREAMBLE, encoding="utf-8")
        spec = Path(tmp) / "spec.json"
        spec.write_text(json.dumps({
            "code": code,
            "csv_paths": {name: str(Path(p).resolve()) for name, p in csv_paths.items()},
        }), encoding="utf-8")
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8", "HOME": tmp}
        try:
            proc = subprocess.run([sys.executable, "-I", str(script), str(spec)], cwd=tmp, env=env,
                                  capture_output=True, text=True, timeout=timeout_s)
        except subprocess.TimeoutExpired:
            return SandboxResult(False, "", f"Zeitlimit von {timeout_s} s überschritten")
    if proc.returncode != 0:
        lines = proc.stderr.strip().splitlines() or ["Unbekannter Fehler"]
        return SandboxResult(False, proc.stdout.strip(), lines[-1])
    return SandboxResult(True, proc.stdout.strip(), None)


_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex)\b",
    re.IGNORECASE)


def check_select(sql: str) -> str | None:
    statement = sql.strip().rstrip(";").strip()
    if ";" in statement:
        return "Nur eine einzelne Anweisung ist erlaubt"
    if not re.match(r"^(select|with)\b", statement, re.IGNORECASE):
        return "Nur SELECT-Abfragen sind erlaubt"
    if _FORBIDDEN.search(statement):
        return "Nur lesende SELECT-Abfragen sind erlaubt"
    return None


def _format_rows(columns: list[str], rows: list[tuple]) -> str:
    lines = [" | ".join(columns)]
    lines += [" | ".join("" if v is None else str(v) for v in row) for row in rows[:50]]
    if len(rows) > 50:
        lines.append("… (weitere Zeilen abgeschnitten)")
    return "\n".join(lines)


def run_sql(sql: str, db_path: Path, allowed_tables: set[str], timeout_s: int = 20) -> SandboxResult:
    error = check_select(sql)
    if error:
        return SandboxResult(False, "", error)
    statement = sql.strip().rstrip(";").strip()
    denied: list[str] = []

    def authorizer(action, arg1, arg2, dbname, source):
        if action == sqlite3.SQLITE_READ and arg1 not in allowed_tables:
            denied.append(arg1)
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    deadline = time.monotonic() + timeout_s
    conn = sqlite3.connect(f"file:{Path(db_path).resolve()}?mode=ro", uri=True)
    try:
        conn.set_authorizer(authorizer)
        conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
        cursor = conn.execute(statement)
        rows = cursor.fetchmany(51)
        columns = [d[0] for d in cursor.description or []]
    except sqlite3.DatabaseError as exc:
        if denied:
            return SandboxResult(False, "", "Zugriff auf Tabelle(n) nicht erlaubt: "
                                 + ", ".join(sorted(set(denied))))
        if "interrupted" in str(exc):
            return SandboxResult(False, "", f"Zeitlimit von {timeout_s} s überschritten")
        return SandboxResult(False, "", f"SQL-Fehler: {exc}")
    finally:
        conn.close()
    return SandboxResult(True, _format_rows(columns, rows), None)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/sandbox -q`
Expected: `16 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/sandbox tests/sandbox tests/__init__.py
git commit -m "feat: sandbox for generated pandas and SQL analysis code

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Shared agent helpers (steps, context, prompts) and test harness

**Files:**
- Create: `app/kmu_rag/agents/steps.py`, `app/kmu_rag/agents/context.py`, `app/kmu_rag/agents/prompts.py`
- Create: `tests/agents/__init__.py`, `tests/agents/conftest.py`
- Test: `tests/agents/test_helpers.py`

- [ ] **Step 1: Write the test harness and a failing test**

`tests/agents/__init__.py`: empty.

`tests/agents/conftest.py`:
```python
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
```

`tests/agents/test_helpers.py`:
```python
from kmu_rag.agents.context import format_context
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.agents import prompts
from tests.agents.conftest import doc


def test_add_step_returns_new_list():
    state = {"steps": []}
    steps = add_step(state, "route", "Route intern", StepTimer(), route="internal")
    assert state["steps"] == []
    assert steps[0].name == "route" and steps[0].data == {"route": "internal"} and steps[0].ms >= 0


def test_format_context_numbers_docs():
    ctx = format_context([doc("file:a.pdf#0", "Alpha"), doc("mail:x#0", "Beta")])
    assert ctx.startswith("[1] file:a.pdf\nAlpha")
    assert "[2] mail:x\nBeta" in ctx
    assert format_context([]) == ""


def test_prompt_markers_are_unique():
    markers = ["ROUTER-AUFGABE", "RELEVANZ-PRÜFUNG", "ANTWORT-AUFGABE", "REFLEKTOR-PRÜFUNG",
               "UMFORMULIERUNG", "DATENANALYSE-AUFGABE", "HALLUZINATIONS-PRÜFUNG", "ANTWORT-PRÜFUNG"]
    texts = [prompts.ROUTER_SYSTEM, prompts.GRADER_SYSTEM, prompts.ANSWER_PROMPT,
             prompts.REFLECTOR_SYSTEM, prompts.REWRITE_SYSTEM, prompts.ANALYST_SYSTEM,
             prompts.LEGACY_HALLUCINATION_SYSTEM, prompts.LEGACY_ANSWERED_SYSTEM]
    for marker, text in zip(markers, texts):
        assert marker in text
        assert sum(marker in t for t in texts) == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/agents/test_helpers.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.agents.context'` (or `.steps`).

- [ ] **Step 3: Implement**

`app/kmu_rag/agents/steps.py`:
```python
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
```

`app/kmu_rag/agents/context.py`:
```python
"""Numbered context blocks; [n] in answers refers to these numbers."""
from __future__ import annotations

from langchain_core.documents import Document


def format_context(docs: list[Document]) -> str:
    blocks = []
    for i, doc in enumerate(docs, start=1):
        title = doc.metadata.get("title") or doc.metadata.get("source_id", "Quelle")
        heading = doc.metadata.get("heading_path")
        header = f"[{i}] {title}" + (f" > {heading}" if heading else "")
        blocks.append(f"{header}\n{doc.page_content}")
    return "\n\n".join(blocks)
```

`app/kmu_rag/agents/prompts.py`:
```python
"""Prompts for all agents. Each system prompt carries a unique uppercase marker (used by tests)."""

ROUTER_SYSTEM = """ROUTER-AUFGABE: Du bist der Manager-Agent eines internen Wissensassistenten der Firma Electric Inc.
Entscheide, welcher spezialisierte Agent die Frage bearbeiten soll:
- "internal": Fragen zu internen Dokumenten, Richtlinien, E-Mails, Chat-Nachrichten, Produkten, Prozessen der Firma.
- "data": Fragen, die Berechnungen oder Auswertungen über Tabellen erfordern (Summen, Durchschnitte, Anzahlen,
  Rankings über Verkaufs-, Einkaufs-, Kunden- oder Mitarbeiterdaten).
- "web": allgemeines Weltwissen oder aktuelle Ereignisse, die nichts mit der Firma zu tun haben.
Im Zweifel wähle "internal".
Antworte ausschließlich mit JSON: {"route": "internal" | "data" | "web", "reason": "<kurze Begründung auf Deutsch>"}"""

GRADER_SYSTEM = """RELEVANZ-PRÜFUNG: Bewerte, ob das DOKUMENT Informationen enthält, die bei der Beantwortung der FRAGE helfen.
Antworte ausschließlich mit JSON: {"relevant": "yes"} oder {"relevant": "no"}."""

ANSWER_PROMPT = """ANTWORT-AUFGABE: Du bist ein interner Wissensassistent. Beantworte die FRAGE ausschließlich mit
Informationen aus dem KONTEXT. Erfinde nichts. Belege jede Aussage mit der Nummer der Quelle in eckigen
Klammern, z. B. [1] oder [2][3]. Antworte in der Sprache der Frage, präzise und in höchstens 8 Sätzen.
Wenn der KONTEXT die Antwort nicht enthält, sage das klar.

KONTEXT:
{context}

FRAGE:
{question}

ANTWORT:"""

REFLECTOR_SYSTEM = """REFLEKTOR-PRÜFUNG: Du prüfst die ANTWORT eines Assistenten auf eine FRAGE anhand des KONTEXTS.
- grounded: Sind alle Aussagen der ANTWORT durch den KONTEXT belegt?
- relevant: Beantwortet die ANTWORT die gestellte FRAGE (und nicht eine andere)?
- complete: Deckt die ANTWORT alle Teile der FRAGE ab?
Eine ehrliche Aussage, dass der KONTEXT die Information nicht enthält, ist grounded, aber nicht complete.
Antworte ausschließlich mit JSON:
{"grounded": true|false, "relevant": true|false, "complete": true|false, "reason": "<kurze Begründung auf Deutsch>"}"""

REWRITE_SYSTEM = """UMFORMULIERUNG: Die bisherige Suche hat keine zufriedenstellende Antwort geliefert.
Formuliere eine neue, präzisere Suchanfrage für die URSPRÜNGLICHE FRAGE. Berücksichtige die KRITIK,
verwende andere Schlüsselbegriffe oder Synonyme und behalte die Sprache der Frage bei.
Antworte ausschließlich mit JSON: {"query": "<neue Suchanfrage>"}"""

ANALYST_SYSTEM = """DATENANALYSE-AUFGABE: Du bist ein Datenanalyse-Agent. Dir stehen die unten beschriebenen
DATENQUELLEN zur Verfügung (CSV-Dateien und Tabellen einer SQLite-Datenbank). Erzeuge genau EINE Auswertung,
die die FRAGE beantwortet.
- Für eine CSV-Datei: Python/pandas-Code. Verfügbar sind `pd` und `dfs` (dict Dateiname -> DataFrame).
  Weise das Ergebnis der Variablen `result` zu. Keine Dateien schreiben, keine Imports außer pandas.
- Für eine SQL-Tabelle: genau eine SELECT-Abfrage (SQLite-Dialekt).
Antworte ausschließlich mit JSON:
{"kind": "pandas" | "sql", "target": "<Dateiname oder Tabellenname>", "code": "<Code oder SELECT>"}"""

LEGACY_HALLUCINATION_SYSTEM = """HALLUZINATIONS-PRÜFUNG: Determine whether the given answer is fully supported by the provided facts.
- If the answer contains any information not present in the facts, set binary_score to "no".
- If the answer is fully grounded in the facts, set binary_score to "yes".
Respond with a JSON object in the format:
{"binary_score": "yes" or "no", "explanation": "..."}"""

LEGACY_ANSWERED_SYSTEM = """ANTWORT-PRÜFUNG: Evaluate whether the generated answer directly and clearly addresses the user's question.
- If the answer responds appropriately to the question, set 'answered' to "yes".
- If it misses the point, is vague, or irrelevant, set 'answered' to "no".
Return a JSON object: {"answered": "yes" or "no", "explanation": "..."}"""
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/agents/test_helpers.py -q`
Expected: `3 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/agents/steps.py app/kmu_rag/agents/context.py app/kmu_rag/agents/prompts.py tests/agents
git commit -m "feat: agent step recording, context formatting and prompts

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Manager Agent (rules, then LLM)

**Files:**
- Create: `app/kmu_rag/agents/manager.py`
- Test: `tests/agents/test_manager.py`

- [ ] **Step 1: Write the failing test**

`tests/agents/test_manager.py`:
```python
import pytest

from kmu_rag.agents.manager import RULES, decide, route
from kmu_rag.config import PipelineConfig

WEB_ON = PipelineConfig(name="t-web-on", web_search=True)
WEB_OFF = PipelineConfig(name="t-web-off", web_search=False)


@pytest.mark.parametrize("question", [
    "Wie hoch ist der Gesamtumsatz pro Kategorie?",
    "What is the average total amount of sales transactions?",
    "Wie viele Kunden kommen aus Österreich laut Datenbank?",
    "Which supplier has the highest total spend?",
])
def test_data_rule(question, scripted):
    chat = scripted([])
    r, reason, method = decide(question, WEB_ON)
    assert (r, method) == ("data", "rule")
    assert reason
    assert chat.calls == []


@pytest.mark.parametrize("question", [
    "Wie ist das Wetter heute in Innsbruck?",
    "What is the current EUR/USD exchange rate?",
])
def test_web_rule(question, scripted):
    scripted([])
    assert decide(question, WEB_ON)[::2] == ("web", "rule")


def test_web_rule_skipped_for_internal_topics(scripted):
    chat = scripted([("ROUTER-AUFGABE", '{"route": "internal", "reason": "Interne Richtlinie"}')])
    assert decide("Was ist die aktuelle Urlaubsregelung bei Electric Inc?", WEB_ON) == (
        "internal", "Interne Richtlinie", "llm")
    assert chat.count("ROUTER-AUFGABE") == 1


def test_pdf_fact_question_goes_to_llm_not_data_rule(scripted):
    scripted([("ROUTER-AUFGABE", '{"route": "internal", "reason": "HR-Richtlinie"}')])
    assert decide("How many sick days do employees get per year?", WEB_ON)[0] == "internal"


def test_web_disabled_never_routes_web(scripted):
    scripted([("ROUTER-AUFGABE", '{"route": "web", "reason": "Weltwissen"}')])
    assert decide("Wie ist das Wetter heute?", WEB_OFF)[0] == "internal"
    assert decide("Wer erfand das Telefon?", WEB_OFF)[0] == "internal"


def test_invalid_llm_answer_defaults_to_internal(scripted):
    scripted([("ROUTER-AUFGABE", "kein json")])
    r, reason, method = decide("Erzähl mir etwas", WEB_ON)
    assert (r, method) == ("internal", "llm")
    assert reason


def test_route_node_records_step(scripted):
    scripted([])
    out = route({"question": "Summe der Ausgaben pro Lieferant?", "config": WEB_ON, "steps": []})
    assert out["route"] == "data"
    step = out["steps"][-1]
    assert step.name == "route" and step.data == {"route": "data", "method": "rule"}
    assert "Datenanalyse" in step.detail


def test_rules_table_shape():
    assert {r.route for r in RULES} == {"data", "web"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/agents/test_manager.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'kmu_rag.agents.manager'`.

- [ ] **Step 3: Implement**

`app/kmu_rag/agents/manager.py`:
```python
"""Manager Agent: predefined decision rules first, LLM router as fallback."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from kmu_rag.agents.prompts import ROUTER_SYSTEM
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.config import PipelineConfig
from kmu_rag.llm import get_chat, invoke_json

ROUTE_LABELS = {"internal": "Interne Wissensbasis", "data": "Datenanalyse", "web": "Websuche"}

_AGGREGATION = (r"\b(summe|gesamt\w*|insgesamt|durchschnitt\w*|mittelwert|median|anzahl|wie ?viele|"
                r"h(ö|oe)chste\w*|niedrigste\w*|maximal\w*|minimal\w*|top ?\d+|"
                r"pro (monat|jahr|kategorie|lieferant|abteilung|land)|"
                r"sum|total|average|mean|how many|count|highest|lowest|maximum|minimum|"
                r"per (month|year|category|supplier|department|country))\b")
_DATA_NOUN = (r"\b(umsatz\w*|verk(ä|ae)uf\w*|transaktion\w*|kund\w*|ausgaben|kosten|bestellung\w*|"
              r"eink(ä|ae)uf\w*|lieferant\w*|kategorie\w*|abteilung\w*|datenbank|tabelle|csv|"
              r"sales|transactions?|customers?|spend\w*|purchases?|revenue|suppliers?|"
              r"categor(y|ies)|staff|departments?|database|table)\b")
_WEB = (r"\b(aktuell\w*|heute|neueste\w*|nachrichten|news|wetter|b(ö|oe)rse|aktienkurs|"
        r"wechselkurs|wikipedia|current|latest|today|weather|stock price|exchange rate)\b")
_INTERNAL = (r"\b(electric inc|unser\w*|intern\w*|firma|unternehmen|kolleg\w*|richtlinie\w*|"
             r"our|company|internal|policy|policies)\b")


@dataclass(frozen=True)
class Rule:
    route: str
    reason: str
    all_of: tuple[str, ...]
    none_of: tuple[str, ...] = field(default=())

    def matches(self, question: str) -> bool:
        return (all(re.search(p, question, re.IGNORECASE) for p in self.all_of)
                and not any(re.search(p, question, re.IGNORECASE) for p in self.none_of))


RULES: tuple[Rule, ...] = (
    Rule("data", "Regel: Kennzahl/Aggregation über strukturierte Daten erkannt",
         all_of=(_AGGREGATION, _DATA_NOUN)),
    Rule("web", "Regel: Frage nach aktuellem bzw. allgemeinem Weltwissen ohne Firmenbezug",
         all_of=(_WEB,), none_of=(_INTERNAL,)),
)

_DEFAULT = {"route": "internal", "reason": "Standard: interne Wissensbasis"}


def decide(question: str, config: PipelineConfig) -> tuple[str, str, str]:
    for rule in RULES:
        if rule.route == "web" and not config.web_search:
            continue
        if rule.matches(question):
            return rule.route, rule.reason, "rule"
    result = invoke_json(get_chat(json_mode=True), ROUTER_SYSTEM, f"FRAGE: {question}", dict(_DEFAULT))
    chosen = str(result.get("route", "internal")).strip().lower()
    reason = str(result.get("reason") or "LLM-Entscheidung")
    if chosen not in ROUTE_LABELS:
        chosen, reason = "internal", _DEFAULT["reason"]
    if chosen == "web" and not config.web_search:
        chosen, reason = "internal", "Websuche deaktiviert – interne Wissensbasis"
    return chosen, reason, "llm"


def route(state: dict) -> dict:
    timer = StepTimer()
    chosen, reason, method = decide(state["question"], state["config"])
    how = "Regel" if method == "rule" else "LLM"
    detail = f"Manager-Agent ({how}): {ROUTE_LABELS[chosen]} – {reason}"
    return {"route": chosen, "route_reason": reason,
            "steps": add_step(state, "route", detail, timer, route=chosen, method=method)}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/agents/test_manager.py -q`
Expected: `12 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/agents/manager.py tests/agents/test_manager.py
git commit -m "feat: manager agent with rule table and LLM fallback router

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Web Search Agent (SearXNG)

**Files:**
- Create: `app/kmu_rag/agents/web_search.py`
- Test: `tests/agents/test_web_search.py`

- [ ] **Step 1: Add httpx explicitly**

Run: `uv add httpx`
Expected: exits 0 (it is usually already a transitive dependency).

- [ ] **Step 2: Write the failing test**

`tests/agents/test_web_search.py`:
```python
import httpx

from kmu_rag.agents import web_search


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def test_search_maps_results_to_documents(monkeypatch):
    payload = {"results": [
        {"title": "Innsbruck", "url": "https://example.org/ibk", "content": "Stadt in Tirol."},
        {"title": "Tirol", "url": "https://example.org/tirol", "content": "Bundesland."},
    ]}
    captured = {}

    def fake_get(url, params, timeout):
        captured.update(url=url, params=params)
        return _Resp(payload)

    monkeypatch.setattr(web_search.httpx, "get", fake_get)
    docs = web_search.search("Innsbruck", n=1)
    assert captured["url"].endswith("/search") and captured["params"]["format"] == "json"
    assert len(docs) == 1
    md = docs[0].metadata
    assert md["source_type"] == "web" and md["source_id"] == "web:https://example.org/ibk"
    assert md["url"] == "https://example.org/ibk" and md["chunk_id"] == "web:https://example.org/ibk#0"
    assert set(md["access_roles"]) == {"manager", "user"}
    assert "Stadt in Tirol." in docs[0].page_content


def test_search_unreachable_returns_empty(monkeypatch):
    def boom(*args, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(web_search.httpx, "get", boom)
    assert web_search.search("x") == []


def test_node_records_step(monkeypatch):
    monkeypatch.setattr(web_search, "search", lambda q, n=5: [])
    out = web_search.web_search_node({"question": "x", "steps": []})
    assert out["documents"] == []
    assert out["steps"][-1].name == "web_search" and out["steps"][-1].data == {"results": 0}
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/agents/test_web_search.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 4: Implement**

`app/kmu_rag/agents/web_search.py`:
```python
"""Web Search Agent: queries the local SearXNG instance. Only the query leaves the network."""
from __future__ import annotations

import logging

import httpx
from langchain_core.documents import Document

from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.settings import get_settings
from kmu_rag.types import ROLES

log = logging.getLogger(__name__)


def search(query: str, n: int = 5) -> list[Document]:
    base = get_settings().searxng_url.rstrip("/")
    try:
        response = httpx.get(f"{base}/search", params={"q": query, "format": "json"}, timeout=10)
        response.raise_for_status()
        results = response.json().get("results", [])
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("SearXNG unreachable or invalid response: %s", exc)
        return []
    docs = []
    for res in results[:n]:
        url = res.get("url", "")
        title = res.get("title") or url
        docs.append(Document(
            page_content=f"{title}\n{res.get('content', '')}".strip(),
            metadata={"source_id": f"web:{url}", "source_type": "web", "title": title, "url": url,
                      "access_roles": list(ROLES), "chunk_id": f"web:{url}#0", "heading_path": "",
                      "entities": {}, "page": None}))
    return docs


def web_search_node(state: dict) -> dict:
    timer = StepTimer()
    docs = search(state["question"])
    detail = (f"Web-Search-Agent: {len(docs)} Ergebnisse über SearXNG" if docs
              else "Web-Search-Agent: keine Ergebnisse (SearXNG nicht erreichbar oder keine Treffer)")
    return {"documents": docs,
            "steps": add_step(state, "web_search", detail, timer, results=len(docs))}
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/agents/test_web_search.py -q`
Expected: `3 passed`.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock app/kmu_rag/agents/web_search.py tests/agents/test_web_search.py
git commit -m "feat: web search agent via local SearXNG

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Data Analysis Agent

**Files:**
- Create: `app/kmu_rag/agents/data_analysis.py`
- Test: `tests/agents/test_data_analysis.py`

- [ ] **Step 1: Write the failing test**

`tests/agents/test_data_analysis.py`:
```python
import json
import sqlite3

import pytest

from kmu_rag.agents import data_analysis
from kmu_rag.settings import get_settings


@pytest.fixture
def data_env(tmp_path, monkeypatch):
    structured = tmp_path / "data" / "structured"
    structured.mkdir(parents=True)
    (structured / "retail.csv").write_text("Category,Total\nA,10\nB,5\nA,7\n", encoding="utf-8")
    (structured / "spend.csv").write_text("Supplier,Cost\nX,1\n", encoding="utf-8")
    conn = sqlite3.connect(structured / "electronic_inc.db")
    conn.execute("CREATE TABLE staff (id INTEGER, name TEXT, department TEXT)")
    conn.execute("CREATE TABLE customers (id INTEGER, name TEXT, country TEXT)")
    conn.executemany("INSERT INTO customers VALUES (?,?,?)", [(1, "Acme", "AT"), (2, "Beta", "AT")])
    conn.commit()
    conn.close()
    sources = tmp_path / "sources.yaml"
    sources.write_text(
        "default: [manager, user]\nrules:\n"
        "  - match: \"csv:spend.csv\"\n    roles: [manager]\n"
        "  - match: \"sql:staff\"\n    roles: [manager]\n", encoding="utf-8")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SOURCES_YAML", str(sources))
    monkeypatch.setenv("VAR_DIR", str(tmp_path / "var"))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_catalog_respects_role(data_env):
    user = {d.source_id for d in data_analysis.catalog("user")}
    manager = {d.source_id for d in data_analysis.catalog("manager")}
    assert user == {"csv:retail.csv", "sql:customers"}
    assert manager == {"csv:retail.csv", "csv:spend.csv", "sql:customers", "sql:staff"}
    retail = next(d for d in data_analysis.catalog("user") if d.name == "retail.csv")
    assert "Category" in retail.schema and "Beispielzeilen" in retail.schema


def test_pandas_plan_runs(data_env, scripted):
    plan = {"kind": "pandas", "target": "retail.csv",
            "code": 'result = dfs["retail.csv"].groupby("Category")["Total"].sum()'}
    scripted([("DATENANALYSE-AUFGABE", json.dumps(plan))])
    out = data_analysis.run_analysis("Umsatz pro Kategorie?", "user")
    assert out.ok and out.attempts == 1
    assert out.document.metadata["source_id"] == "csv:retail.csv"
    assert out.document.metadata["source_type"] == "csv"
    assert "17" in out.document.page_content


def test_sql_plan_runs(data_env, scripted):
    plan = {"kind": "sql", "target": "customers",
            "code": "SELECT country, count(*) AS n FROM customers GROUP BY country"}
    scripted([("DATENANALYSE-AUFGABE", json.dumps(plan))])
    out = data_analysis.run_analysis("Kunden pro Land?", "user")
    assert out.ok and "AT | 2" in out.document.page_content
    assert out.document.metadata["source_id"] == "sql:customers"


def test_forbidden_table_for_user_fails_after_repair(data_env, scripted):
    plan = {"kind": "sql", "target": "staff", "code": "SELECT * FROM staff"}
    chat = scripted([("DATENANALYSE-AUFGABE", json.dumps(plan))])
    out = data_analysis.run_analysis("Alle Mitarbeiter?", "user")
    assert not out.ok and out.attempts == 2
    assert chat.count("DATENANALYSE-AUFGABE") == 2
    assert out.document is None


def test_repair_succeeds_on_second_attempt(data_env, scripted):
    bad = {"kind": "pandas", "target": "retail.csv", "code": "result = undefined_name"}
    good = {"kind": "pandas", "target": "retail.csv", "code": 'result = int(dfs["retail.csv"]["Total"].sum())'}
    chat = scripted([("DATENANALYSE-AUFGABE", [json.dumps(bad), json.dumps(good)])])
    out = data_analysis.run_analysis("Gesamtumsatz?", "user")
    assert out.ok and out.attempts == 2 and "22" in out.document.page_content
    assert "FEHLER" in chat.calls[-1]


def test_node_success_and_failure(data_env, scripted, monkeypatch):
    plan = {"kind": "pandas", "target": "retail.csv", "code": "result = 1"}
    scripted([("DATENANALYSE-AUFGABE", json.dumps(plan))])
    ok = data_analysis.data_analysis_node({"question": "q", "role": "user", "steps": []})
    assert len(ok["documents"]) == 1 and ok["steps"][-1].data["ok"] is True

    monkeypatch.setattr(data_analysis, "catalog", lambda role: [])
    fail = data_analysis.data_analysis_node({"question": "q", "role": "user", "steps": []})
    assert fail["documents"] == [] and fail["steps"][-1].data["ok"] is False
    assert "Fallback" in fail["steps"][-1].detail
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/agents/test_data_analysis.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement**

`app/kmu_rag/agents/data_analysis.py`:
```python
"""Data Analysis Agent: LLM writes pandas code (CSV) or a SELECT (SQLite); runs in the sandbox.

Replaces PandasAI from the Zwischenbericht: same function, fewer dependencies, works with the
small local model. Datasets are whitelisted per role via AccessPolicy on csv:<name> / sql:<table>.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pandas as pd
from langchain_core.documents import Document

from kmu_rag.access import AccessPolicy
from kmu_rag.agents.prompts import ANALYST_SYSTEM
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.llm import get_chat, invoke_json
from kmu_rag.sandbox.runner import SandboxResult, run_python, run_sql
from kmu_rag.settings import get_settings

DB_NAME = "electronic_inc.db"


@dataclass
class Dataset:
    source_id: str
    kind: Literal["csv", "sql"]
    name: str
    path: Path
    schema: str


@dataclass
class AnalysisOutcome:
    ok: bool
    document: Document | None
    dataset: str | None
    kind: str | None
    code: str
    output: str
    error: str | None
    attempts: int


def _csv_schema(path: Path) -> str:
    df = pd.read_csv(path, nrows=200)
    columns = ", ".join(f"{c} ({df[c].dtype})" for c in df.columns)
    return f"Spalten: {columns}\nBeispielzeilen:\n{df.head(3).to_csv(index=False)}"


def _sql_schemas(db: Path) -> list[tuple[str, str]]:
    conn = sqlite3.connect(f"file:{db.resolve()}?mode=ro", uri=True)
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        out = []
        for table in tables:
            cols = conn.execute(f'PRAGMA table_info("{table}")').fetchall()
            col_text = ", ".join(f"{c[1]} ({c[2]})" for c in cols)
            rows = conn.execute(f'SELECT * FROM "{table}" LIMIT 3').fetchall()
            sample = "\n".join(" | ".join(str(v) for v in row) for row in rows)
            out.append((table, f"Spalten: {col_text}\nBeispielzeilen:\n{sample}"))
        return out
    finally:
        conn.close()


def catalog(role: str) -> list[Dataset]:
    structured = get_settings().data_dir / "structured"
    policy = AccessPolicy.load()
    datasets: list[Dataset] = []
    for path in sorted(structured.glob("*.csv")):
        source_id = f"csv:{path.name}"
        if policy.allows(role, source_id):
            datasets.append(Dataset(source_id, "csv", path.name, path, _csv_schema(path)))
    db = structured / DB_NAME
    if db.exists():
        for table, schema in _sql_schemas(db):
            source_id = f"sql:{table}"
            if policy.allows(role, source_id):
                datasets.append(Dataset(source_id, "sql", table, db, schema))
    return datasets


def _execute(plan: dict, datasets: list[Dataset]) -> tuple[SandboxResult, Dataset | None]:
    kind = str(plan.get("kind", "")).lower()
    target = str(plan.get("target", ""))
    code = str(plan.get("code", ""))
    csvs = [d for d in datasets if d.kind == "csv"]
    tables = [d for d in datasets if d.kind == "sql"]
    if kind == "pandas":
        dataset = next((d for d in csvs if d.name == target), csvs[0] if csvs else None)
        if dataset is None:
            return SandboxResult(False, "", "Keine freigegebene CSV-Datei verfügbar"), None
        return run_python(code, {d.name: d.path for d in csvs}), dataset
    if kind == "sql":
        if not tables:
            return SandboxResult(False, "", "Keine freigegebene Datenbanktabelle verfügbar"), None
        dataset = next((d for d in tables if d.name == target), tables[0])
        return run_sql(code, tables[0].path, {d.name for d in tables}), dataset
    return SandboxResult(False, "", f"Unbekannte Art der Auswertung: {kind!r}"), None


def run_analysis(question: str, role: str) -> AnalysisOutcome:
    datasets = catalog(role)
    if not datasets:
        return AnalysisOutcome(False, None, None, None, "", "",
                               "Keine für diese Rolle freigegebenen Datenquellen", 0)
    sources_text = "\n\n".join(f"### {d.name} (Typ: {d.kind})\n{d.schema}" for d in datasets)
    user = f"DATENQUELLEN:\n{sources_text}\n\nFRAGE: {question}"
    chat = get_chat(json_mode=True)
    plan = invoke_json(chat, ANALYST_SYSTEM, user, {})
    result, dataset = SandboxResult(False, "", "Kein Plan"), None
    for attempt in (1, 2):
        result, dataset = _execute(plan, datasets)
        if result.ok and dataset is not None:
            content = (f"Auswertung von {dataset.name} ({plan.get('kind')})\n"
                       f"Code:\n{plan.get('code', '')}\n\nErgebnis:\n{result.output}")
            doc = Document(page_content=content, metadata={
                "source_id": dataset.source_id, "source_type": dataset.kind, "title": dataset.name,
                "url": None, "access_roles": AccessPolicy.load().roles_for(dataset.source_id),
                "chunk_id": f"{dataset.source_id}#analysis", "heading_path": "", "entities": {},
                "page": None})
            return AnalysisOutcome(True, doc, dataset.source_id, str(plan.get("kind")),
                                   str(plan.get("code", "")), result.output, None, attempt)
        if attempt == 1:
            plan = invoke_json(chat, ANALYST_SYSTEM,
                               f"{user}\n\nVORHERIGER VERSUCH:\n{json.dumps(plan, ensure_ascii=False)}\n"
                               f"FEHLER: {result.error}\nKorrigiere die Auswertung.", {})
    return AnalysisOutcome(False, None, dataset.source_id if dataset else None,
                           str(plan.get("kind")) if plan else None, str(plan.get("code", "")),
                           result.output, result.error, 2)


def data_analysis_node(state: dict) -> dict:
    timer = StepTimer()
    outcome = run_analysis(state["question"], state["role"])
    if outcome.ok:
        detail = (f"Data-Analysis-Agent: Auswertung von {outcome.dataset} ({outcome.kind}) "
                  f"erfolgreich nach {outcome.attempts} Versuch(en)")
        docs = [outcome.document]
    else:
        detail = (f"Data-Analysis-Agent fehlgeschlagen ({outcome.error}) – "
                  f"Fallback auf interne Wissensbasis")
        docs = []
    return {"documents": docs,
            "steps": add_step(state, "data_analysis", detail, timer, ok=outcome.ok,
                              dataset=outcome.dataset, kind=outcome.kind, code=outcome.code,
                              attempts=outcome.attempts)}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/agents/test_data_analysis.py -q`
Expected: `6 passed`.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/agents/data_analysis.py tests/agents/test_data_analysis.py
git commit -m "feat: data analysis agent with role whitelist and self-repair

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Retrieval agent, generation, reflector, legacy grader

**Files:**
- Create: `app/kmu_rag/agents/retrieval_agent.py`, `app/kmu_rag/agents/generate.py`, `app/kmu_rag/agents/reflector.py`, `app/kmu_rag/agents/legacy.py`
- Test: `tests/agents/test_nodes.py`

- [ ] **Step 1: Write the failing test**

`tests/agents/test_nodes.py`:
```python
from kmu_rag.agents import reflector, retrieval_agent
from kmu_rag.agents.generate import generate_node
from kmu_rag.agents.legacy import legacy_grade_node
from kmu_rag.config import PipelineConfig
from tests.agents.conftest import doc

AGENTS_WEB = PipelineConfig(name="t-aw", agents=True, web_search=True)
SINGLE = PipelineConfig(name="t-single", agents=False, web_search=False)


def test_grade_keeps_relevant_only(scripted):
    scripted([("Alpha", '{"relevant": "yes"}'), ("Beta", '{"relevant": "no"}')])
    state = {"question": "q", "config": AGENTS_WEB, "steps": [],
             "documents": [doc("a#0", "Alpha"), doc("b#0", "Beta")]}
    out = retrieval_agent.grade_node(state)
    assert [d.page_content for d in out["documents"]] == ["Alpha"]
    assert out["steps"][-1].data == {"kept": 1, "total": 2}


def test_grade_none_relevant_agents_with_web_leaves_empty(scripted):
    scripted([("RELEVANZ-PRÜFUNG", '{"relevant": "no"}')])
    state = {"question": "q", "config": AGENTS_WEB, "steps": [], "documents": [doc("a#0", "A")]}
    out = retrieval_agent.grade_node(state)
    assert out["documents"] == []
    assert retrieval_agent.after_grade({**state, **out}) == "web_search"


def test_grade_none_relevant_single_agent_keeps_all(scripted):
    scripted([("RELEVANZ-PRÜFUNG", '{"relevant": "no"}')])
    state = {"question": "q", "config": SINGLE, "steps": [], "documents": [doc("a#0", "A")]}
    out = retrieval_agent.grade_node(state)
    assert len(out["documents"]) == 1
    assert retrieval_agent.after_grade({**state, **out}) == "generate"


def test_generate_uses_original_question_and_counts_runs(scripted):
    chat = scripted([("ANTWORT-AUFGABE", "Antwort [1]")])
    state = {"question": "umformuliert", "original_question": "Original?", "run": 1,
             "steps": [], "documents": [doc("a#0", "Kontext A")]}
    out = generate_node(state)
    assert out["generation"] == "Antwort [1]" and out["run"] == 2
    assert "Original?" in chat.calls[-1] and "[1] a\nKontext A" in chat.calls[-1]


def test_reflect_accept_and_reject(scripted):
    cfg = PipelineConfig(name="t-r", max_runs=3)
    base = {"original_question": "q", "context": "c", "generation": "g", "steps": [], "config": cfg}
    scripted([("REFLEKTOR-PRÜFUNG", '{"grounded": true, "relevant": true, "complete": true, "reason": "ok"}')])
    out = reflector.reflect({**base, "run": 1})
    assert out["reflection"]["ok"] is True
    assert reflector.after_reflect({**base, **out, "run": 1}) == "accept"
    assert out["steps"][-1].data["grounded"] is True

    scripted([("REFLEKTOR-PRÜFUNG", '{"grounded": false, "relevant": true, "complete": true, "reason": "unbelegt"}')])
    out = reflector.reflect({**base, "run": 1})
    assert out["reflection"]["ok"] is False
    assert reflector.after_reflect({**base, **out, "run": 1}) == "retry"
    assert reflector.after_reflect({**base, **out, "run": 3}) == "give_up"


def test_rewrite_and_give_up(scripted):
    scripted([("UMFORMULIERUNG", '{"query": "neue Suchanfrage"}')])
    state = {"original_question": "q", "question": "q", "reflection": {"reason": "fehlt"}, "steps": []}
    out = reflector.rewrite_node(state)
    assert out["question"] == "neue Suchanfrage"
    give_up = reflector.give_up_node({"run": 3, "steps": []})
    assert give_up["generation"] == reflector.REFUSAL_DE and give_up["gave_up"] is True


def test_legacy_grader_decisions(scripted):
    cfg = PipelineConfig(name="t-legacy", max_runs=3)
    base = {"question": "q", "generation": "g", "documents": [doc("a#0", "A")], "steps": [], "config": cfg}
    scripted([("HALLUZINATIONS-PRÜFUNG", '{"binary_score": "yes"}'),
              ("ANTWORT-PRÜFUNG", '{"answered": "yes"}')])
    assert legacy_grade_node({**base, "run": 1})["reflection"]["decision"] == "end"
    scripted([("HALLUZINATIONS-PRÜFUNG", '{"binary_score": "no"}')])
    assert legacy_grade_node({**base, "run": 1})["reflection"]["decision"] == "retry"
    assert legacy_grade_node({**base, "run": 3})["reflection"]["decision"] == "end"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/agents/test_nodes.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement the retrieval agent**

`app/kmu_rag/agents/retrieval_agent.py`:
```python
"""Internal Retrieval Agent: retrieve (RBAC-filtered) + LLM relevance grading + fallback decision."""
from __future__ import annotations

from kmu_rag.agents.prompts import GRADER_SYSTEM
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.llm import get_chat, invoke_json
from kmu_rag.retrieval import retrieve


def retrieve_node(state: dict) -> dict:
    timer = StepTimer()
    docs = retrieve(state["question"], state["role"], state["config"])
    detail = f"Internal-Retrieval-Agent: {len(docs)} Abschnitte abgerufen (Suchanfrage: „{state['question']}“)"
    return {"documents": docs,
            "steps": add_step(state, "retrieve", detail, timer,
                              sources=[d.metadata.get("source_id") for d in docs])}


def grade_node(state: dict) -> dict:
    timer = StepTimer()
    docs = state.get("documents", [])
    chat = get_chat(json_mode=True)
    kept = []
    for d in docs:
        result = invoke_json(chat, GRADER_SYSTEM,
                             f"DOKUMENT:\n{d.page_content}\n\nFRAGE: {state['question']}",
                             {"relevant": "no"})
        if str(result.get("relevant", "no")).strip().lower() in ("yes", "ja", "true"):
            kept.append(d)
    config = state["config"]
    accepted = len(kept)
    web_fallback = config.agents and config.web_search
    detail = f"Relevanzprüfung: {accepted} von {len(docs)} Abschnitten relevant"
    if not kept and web_fallback:
        detail += " – Fallback auf Websuche"
    elif not kept and docs:
        kept = list(docs)  # legacy behaviour: keep everything rather than answer from nothing
        detail += " – keine eindeutig relevant, alle werden verwendet"
    return {"documents": kept,
            "steps": add_step(state, "grade", detail, timer, kept=accepted, total=len(docs))}


def after_grade(state: dict) -> str:
    config = state["config"]
    if not state.get("documents") and config.agents and config.web_search:
        return "web_search"
    return "generate"
```

- [ ] **Step 4: Implement generation**

`app/kmu_rag/agents/generate.py`:
```python
"""Answer generation with numbered source citations."""
from __future__ import annotations

from langchain_core.messages import HumanMessage

from kmu_rag.agents.context import format_context
from kmu_rag.agents.prompts import ANSWER_PROMPT
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.llm import get_chat


def generate_node(state: dict) -> dict:
    timer = StepTimer()
    context = format_context(state.get("documents", []))
    question = state.get("original_question") or state["question"]
    prompt = ANSWER_PROMPT.format(context=context or "(kein Kontext gefunden)", question=question)
    generation = str(get_chat().invoke([HumanMessage(content=prompt)]).content).strip()
    run = state.get("run", 0) + 1
    return {"generation": generation, "context": context, "run": run,
            "steps": add_step(state, "generate", f"Antwort generiert (Durchlauf {run})", timer, run=run,
                              context=context)}
```

- [ ] **Step 5: Implement the reflector**

`app/kmu_rag/agents/reflector.py`:
```python
"""Reflector Agent: checks grounded/relevant/complete; on failure rewrites the query and
restarts at the Manager; after max_runs answers with the German refusal."""
from __future__ import annotations

from kmu_rag.agents.prompts import REFLECTOR_SYSTEM, REWRITE_SYSTEM
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.llm import get_chat, invoke_json

REFUSAL_DE = ("Es liegen keine ausreichenden oder widersprüchliche Daten vor, "
              "um diese Frage zuverlässig zu beantworten.")
_CRITERIA = ("grounded", "relevant", "complete")


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("true", "yes", "ja", "1")


def reflect(state: dict) -> dict:
    timer = StepTimer()
    run = state.get("run", 1)
    result = invoke_json(
        get_chat(json_mode=True), REFLECTOR_SYSTEM,
        f"FRAGE: {state['original_question']}\n\nKONTEXT:\n{state.get('context') or '(leer)'}\n\n"
        f"ANTWORT:\n{state.get('generation', '')}",
        {"grounded": False, "relevant": False, "complete": False, "reason": "Keine gültige Bewertung"})
    verdict = {c: _truthy(result.get(c)) for c in _CRITERIA}
    verdict["reason"] = str(result.get("reason") or "")
    verdict["ok"] = all(verdict[c] for c in _CRITERIA)
    detail = (f"Reflektor-Agent (Durchlauf {run}): Antwort akzeptiert" if verdict["ok"]
              else f"Reflektor-Agent (Durchlauf {run}): abgelehnt – {verdict['reason']}")
    return {"reflection": verdict, "steps": add_step(state, "reflect", detail, timer, run=run, **verdict)}


def after_reflect(state: dict) -> str:
    if state["reflection"]["ok"]:
        return "accept"
    if state.get("run", 0) < state["config"].max_runs:
        return "retry"
    return "give_up"


def rewrite_node(state: dict) -> dict:
    timer = StepTimer()
    original = state["original_question"]
    result = invoke_json(
        get_chat(json_mode=True), REWRITE_SYSTEM,
        f"URSPRÜNGLICHE FRAGE: {original}\nBISHERIGE SUCHANFRAGE: {state['question']}\n"
        f"KRITIK: {state.get('reflection', {}).get('reason', '')}",
        {"query": original})
    query = str(result.get("query") or original).strip() or original
    return {"question": query,
            "steps": add_step(state, "rewrite", f"Neue Suchanfrage: „{query}“ – Retrieval wird neu gestartet",
                              timer, query=query)}


def give_up_node(state: dict) -> dict:
    timer = StepTimer()
    runs = state.get("run", 0)
    return {"generation": REFUSAL_DE, "gave_up": True,
            "steps": add_step(state, "give_up",
                              f"Nach {runs} Durchläufen keine ausreichend belegte Antwort – Nutzer wird informiert",
                              timer, runs=runs)}
```

- [ ] **Step 6: Implement the legacy grader (S0)**

`app/kmu_rag/agents/legacy.py`:
```python
"""S0 only: the prototype's original hallucination + answered grader that loops back to generate."""
from __future__ import annotations

from kmu_rag.agents.prompts import LEGACY_ANSWERED_SYSTEM, LEGACY_HALLUCINATION_SYSTEM
from kmu_rag.agents.steps import StepTimer, add_step
from kmu_rag.llm import get_chat, invoke_json


def legacy_grade_node(state: dict) -> dict:
    timer = StepTimer()
    chat = get_chat(json_mode=True)
    run, max_runs = state.get("run", 1), state["config"].max_runs
    facts = "\n\n".join(d.page_content for d in state.get("documents", []))
    hall = invoke_json(chat, LEGACY_HALLUCINATION_SYSTEM,
                       f"FACTS:\n{facts}\nANSWER:{state.get('generation', '')}", {"binary_score": "no"})
    grounded = str(hall.get("binary_score", "no")).lower() == "yes"
    answered = False
    if not grounded and run < max_runs:
        decision = "retry"
    else:
        ans = invoke_json(chat, LEGACY_ANSWERED_SYSTEM,
                          f"QUESTION:\n{state['question']}\nANSWER:{state.get('generation', '')}",
                          {"answered": "no"})
        answered = str(ans.get("answered", "no")).lower() == "yes"
        decision = "end" if answered or run >= max_runs else "retry"
    detail = f"Legacy-Prüfung (Durchlauf {run}): belegt={grounded}, beantwortet={answered} → {decision}"
    return {"reflection": {"grounded": grounded, "answered": answered, "decision": decision},
            "steps": add_step(state, "legacy_grade", detail, timer, grounded=grounded,
                              answered=answered, decision=decision)}
```

- [ ] **Step 7: Run test to verify it passes**

Run: `uv run pytest tests/agents/test_nodes.py -q`
Expected: `7 passed`.

- [ ] **Step 8: Commit**

```bash
git add app/kmu_rag/agents/retrieval_agent.py app/kmu_rag/agents/generate.py app/kmu_rag/agents/reflector.py app/kmu_rag/agents/legacy.py tests/agents/test_nodes.py
git commit -m "feat: retrieval agent, generation, reflector and legacy grader nodes

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Graph assembly

**Files:**
- Replace: `app/kmu_rag/agents/graph.py`
- Test: `tests/agents/test_graph.py`

- [ ] **Step 1: Write the failing test**

`tests/agents/test_graph.py`:
```python
import pytest

from kmu_rag.agents import graph as graph_mod
from kmu_rag.agents.reflector import REFUSAL_DE
from kmu_rag.config import PipelineConfig
from tests.agents.conftest import doc

S2 = PipelineConfig(name="t-s2", retrieval="dense", rerank=False, embedding="base",
                    agents=True, reflector=True, web_search=True)
S1 = PipelineConfig(name="t-s1", retrieval="dense", rerank=False, embedding="base",
                    agents=True, reflector=False, web_search=True)
S0 = PipelineConfig(name="t-s0", chunking="fixed", retrieval="dense", rerank=False, embedding="base",
                    agents=False, reflector=False, web_search=False, source_types=("pdf",),
                    legacy_grader=True)

ACCEPT = '{"grounded": true, "relevant": true, "complete": true, "reason": "ok"}'
REJECT = '{"grounded": false, "relevant": true, "complete": false, "reason": "unbelegt"}'


@pytest.fixture
def fake_retrieval(monkeypatch):
    calls = []

    def fake(question, role, config, store=None):
        calls.append(question)
        return [doc("file:hr.pdf#0", "Employees get 10 sick days per year.")]

    monkeypatch.setattr("kmu_rag.agents.retrieval_agent.retrieve", fake)
    return calls


@pytest.fixture
def fake_web(monkeypatch):
    calls = []

    def fake(query, n=5):
        calls.append(query)
        return [doc("web:https://x.org#0", "Web fact", source_type="web")]

    monkeypatch.setattr("kmu_rag.agents.web_search.search", fake)
    return calls


def run(config, question="How many sick days?", role="user"):
    graph = graph_mod.build_graph(config)
    return graph.invoke(graph_mod.initial_state(question, role, config), {"recursion_limit": 60})


def names(state):
    return [s.name for s in state["steps"]]


def test_internal_route_accepts_first_answer(scripted, fake_retrieval):
    scripted([("ROUTER-AUFGABE", '{"route": "internal", "reason": "HR"}'),
              ("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'),
              ("ANTWORT-AUFGABE", "10 Tage [1]"),
              ("REFLEKTOR-PRÜFUNG", ACCEPT)])
    final = run(S2)
    assert names(final) == ["route", "retrieve", "grade", "generate", "reflect"]
    assert final["generation"] == "10 Tage [1]" and final["run"] == 1 and not final.get("gave_up")


def test_grader_rejects_all_falls_back_to_web(scripted, fake_retrieval, fake_web):
    scripted([("ROUTER-AUFGABE", '{"route": "internal", "reason": "intern"}'),
              ("RELEVANZ-PRÜFUNG", '{"relevant": "no"}'),
              ("ANTWORT-AUFGABE", "Web fact [1]"),
              ("REFLEKTOR-PRÜFUNG", ACCEPT)])
    final = run(S2)
    assert names(final) == ["route", "retrieve", "grade", "web_search", "generate", "reflect"]
    assert final["route"] == "internal"
    assert final["documents"][0].metadata["source_type"] == "web"


def test_reflector_gives_up_after_three_runs(scripted, fake_retrieval):
    chat = scripted([("ROUTER-AUFGABE", '{"route": "internal", "reason": "intern"}'),
                     ("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'),
                     ("ANTWORT-AUFGABE", "Vielleicht 12 Tage"),
                     ("REFLEKTOR-PRÜFUNG", REJECT),
                     ("UMFORMULIERUNG", '{"query": "sick leave days per year policy"}')])
    final = run(S2)
    assert final["run"] == 3 and final["gave_up"] is True
    assert final["generation"] == REFUSAL_DE
    assert names(final).count("rewrite") == 2 and names(final).count("route") == 3
    assert names(final)[-1] == "give_up"
    assert fake_retrieval == ["How many sick days?", "sick leave days per year policy",
                              "sick leave days per year policy"]
    assert chat.count("REFLEKTOR-PRÜFUNG") == 3


def test_reflector_retry_then_accept(scripted, fake_retrieval):
    scripted([("ROUTER-AUFGABE", '{"route": "internal", "reason": "intern"}'),
              ("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'),
              ("ANTWORT-AUFGABE", "10 Tage [1]"),
              ("REFLEKTOR-PRÜFUNG", [REJECT, ACCEPT]),
              ("UMFORMULIERUNG", '{"query": "sick days"}')])
    final = run(S2)
    assert final["run"] == 2 and not final.get("gave_up")


def test_s1_has_no_reflector(scripted, fake_retrieval):
    scripted([("ROUTER-AUFGABE", '{"route": "internal", "reason": "intern"}'),
              ("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'),
              ("ANTWORT-AUFGABE", "10 Tage [1]")])
    assert names(run(S1)) == ["route", "retrieve", "grade", "generate"]


def test_data_route_failure_falls_back_to_retrieval(scripted, fake_retrieval, monkeypatch):
    monkeypatch.setattr("kmu_rag.agents.data_analysis.catalog", lambda role: [])
    scripted([("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'),
              ("ANTWORT-AUFGABE", "Antwort [1]"),
              ("REFLEKTOR-PRÜFUNG", ACCEPT)])
    final = run(S2, question="Wie hoch ist der Gesamtumsatz pro Kategorie?")
    assert names(final)[:4] == ["route", "data_analysis", "retrieve", "grade"]
    assert final["route"] == "data"


def test_s0_legacy_loop(scripted, fake_retrieval):
    scripted([("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'),
              ("ANTWORT-AUFGABE", "10 Tage"),
              ("HALLUZINATIONS-PRÜFUNG", ['{"binary_score": "no"}', '{"binary_score": "yes"}']),
              ("ANTWORT-PRÜFUNG", '{"answered": "yes"}')])
    final = run(S0)
    assert names(final) == ["retrieve", "grade", "generate", "legacy_grade", "generate", "legacy_grade"]
    assert final["run"] == 2


def test_build_graph_is_cached():
    assert graph_mod.build_graph(S1) is graph_mod.build_graph(S1)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/agents/test_graph.py -q`
Expected: FAIL (M1's graph has no `initial_state`/agent nodes).

- [ ] **Step 3: Implement**

Replace `app/kmu_rag/agents/graph.py`:
```python
"""LangGraph assembly for all presets.

agents=True:  manager → {retrieve→grade(→web_search) | data_analysis(→retrieve) | web_search} → generate
agents=False: retrieve → grade → generate
then: legacy_grade loop (S0) | reflect → rewrite → manager/retrieve (max_runs) → give_up | END
"""
from __future__ import annotations

from functools import lru_cache
from typing import TypedDict

from langchain_core.documents import Document
from langgraph.graph import END, StateGraph

from kmu_rag.agents.data_analysis import data_analysis_node
from kmu_rag.agents.generate import generate_node
from kmu_rag.agents.legacy import legacy_grade_node
from kmu_rag.agents.manager import route
from kmu_rag.agents.reflector import after_reflect, give_up_node, reflect, rewrite_node
from kmu_rag.agents.retrieval_agent import after_grade, grade_node, retrieve_node
from kmu_rag.agents.web_search import web_search_node
from kmu_rag.config import PipelineConfig
from kmu_rag.types import Step


class GraphState(TypedDict, total=False):
    question: str
    original_question: str
    role: str
    config: PipelineConfig
    route: str
    route_reason: str
    documents: list[Document]
    context: str
    generation: str
    run: int
    gave_up: bool
    reflection: dict
    steps: list[Step]


def initial_state(question: str, role: str, config: PipelineConfig) -> GraphState:
    return GraphState(question=question, original_question=question, role=role, config=config,
                      route="", route_reason="", documents=[], context="", generation="", run=0,
                      gave_up=False, reflection={}, steps=[])


def _after_data(state: dict) -> str:
    return "generate" if state.get("documents") else "retrieve"


# NB: these wrappers look nodes up at call time so tests can monkeypatch module functions.
def _web_search(state: dict) -> dict:
    return web_search_node(state)


@lru_cache(maxsize=None)
def build_graph(config: PipelineConfig):
    g = StateGraph(GraphState)
    g.add_node("retrieve", retrieve_node)
    g.add_node("grade", grade_node)
    g.add_node("generate", generate_node)
    g.add_edge("retrieve", "grade")

    if config.agents:
        g.add_node("manager", route)
        g.add_node("data_analysis", data_analysis_node)
        g.add_node("web_search", _web_search)
        g.set_entry_point("manager")
        g.add_conditional_edges("manager", lambda s: s["route"],
                                {"internal": "retrieve", "data": "data_analysis", "web": "web_search"})
        g.add_conditional_edges("grade", after_grade, {"generate": "generate", "web_search": "web_search"})
        g.add_conditional_edges("data_analysis", _after_data, {"generate": "generate", "retrieve": "retrieve"})
        g.add_edge("web_search", "generate")
    else:
        g.set_entry_point("retrieve")
        g.add_edge("grade", "generate")

    if config.legacy_grader:
        g.add_node("legacy_grade", legacy_grade_node)
        g.add_edge("generate", "legacy_grade")
        g.add_conditional_edges("legacy_grade", lambda s: s["reflection"]["decision"],
                                {"retry": "generate", "end": END})
    elif config.reflector:
        g.add_node("reflect", reflect)
        g.add_node("rewrite", rewrite_node)
        g.add_node("give_up", give_up_node)
        g.add_edge("generate", "reflect")
        g.add_conditional_edges("reflect", after_reflect,
                                {"accept": END, "retry": "rewrite", "give_up": "give_up"})
        g.add_edge("rewrite", "manager" if config.agents else "retrieve")
        g.add_edge("give_up", END)
    else:
        g.add_edge("generate", END)
    return g.compile()
```

Note on monkeypatching: `retrieval_agent.retrieve_node` resolves `retrieve` from its module globals at call time, `data_analysis_node` resolves `catalog`, and `web_search_node` resolves `search` — so the test fixtures' `monkeypatch.setattr("kmu_rag.agents.<module>.<name>", ...)` take effect even though the graph is cached.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/agents/test_graph.py -q`
Expected: `8 passed`.

- [ ] **Step 4b: Remove the superseded M1 S0 modules**

```bash
git rm app/kmu_rag/agents/state.py app/kmu_rag/agents/single.py tests/agents/test_single.py
grep -rn "agents.state\|agents.single\|build_single_graph" app tests || echo "clean"
uv run pytest -q
```
Expected: `clean`, then all tests pass (fix any leftover import before committing).

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/agents/graph.py tests/agents/test_graph.py
git commit -m "feat: assemble agent graph with reflector loop and S0 legacy loop

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Final `answer()` and default preset S2

**Files:**
- Replace: `app/kmu_rag/answer.py`
- Modify: `app/kmu_rag/config.py` (`DEFAULT_PRESET`)
- Test: `tests/test_answer.py`

- [ ] **Step 1: Write the failing test**

`tests/test_answer.py`:
```python
import json

import pytest

from kmu_rag import config as cfgmod
from kmu_rag.answer import answer
from kmu_rag.config import PipelineConfig
from kmu_rag.types import AnswerResult
from tests.agents.conftest import doc

CFG = PipelineConfig(name="t-answer", retrieval="dense", rerank=False, embedding="base",
                     agents=True, reflector=True, web_search=False)


@pytest.fixture
def two_docs(monkeypatch):
    docs = [doc("file:hr.pdf#0", "Sick leave: 10 days."),
            doc("mail:HR/t1#0", "Reminder: sick note after 3 days.", source_type="mail")]
    docs[0].metadata["score"] = 0.9
    docs[0].metadata["entities"] = {"DATE": ["10 days"]}
    monkeypatch.setattr("kmu_rag.agents.retrieval_agent.retrieve", lambda q, r, c, store=None: docs)


def test_default_preset_is_s2():
    assert cfgmod.DEFAULT_PRESET == "S2"


def test_answer_result_shape(scripted, two_docs):
    scripted([("ROUTER-AUFGABE", '{"route": "internal", "reason": "HR-Thema"}'),
              ("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'),
              ("ANTWORT-AUFGABE", "10 Tage [1], Attest ab Tag 3 [2]."),
              ("REFLEKTOR-PRÜFUNG", '{"grounded": true, "relevant": true, "complete": true, "reason": "ok"}')])
    result = answer("Wie viele Krankentage?", role="user", config=CFG)
    assert isinstance(result, AnswerResult)
    assert result.config_name == "t-answer" and result.role == "user"
    assert result.route == "internal" and result.route_reason == "HR-Thema"
    assert [s.index for s in result.sources] == [1, 2]
    assert result.sources[0].source_id == "file:hr.pdf" and result.sources[0].score == 0.9
    assert result.sources[0].entities == {"DATE": ["10 days"]}
    assert result.sources[1].type == "mail"
    assert result.runs == 1 and result.gave_up is False
    assert result.latency_ms >= 0 and len(result.id) == 32
    assert [s.name for s in result.steps] == ["route", "retrieve", "grade", "generate", "reflect"]
    json.dumps(result.to_dict(), ensure_ascii=False)


def test_answer_rejects_unknown_role():
    with pytest.raises(ValueError):
        answer("x", role="admin", config=CFG)


def test_answer_accepts_preset_name(scripted, two_docs, monkeypatch):
    seen = []
    real = cfgmod.get_preset
    monkeypatch.setattr("kmu_rag.answer.get_preset", lambda name: seen.append(name) or real(name))
    scripted([("RELEVANZ-PRÜFUNG", '{"relevant": "yes"}'), ("ANTWORT-AUFGABE", "x"),
              ("HALLUZINATIONS-PRÜFUNG", '{"binary_score": "yes"}'),
              ("ANTWORT-PRÜFUNG", '{"answered": "yes"}')])
    result = answer("Wie viele Krankentage?", config="S0")
    assert seen == ["S0"] and result.config_name == "S0" and result.route == "internal"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_answer.py -q`
Expected: FAIL (`DEFAULT_PRESET` is `"S0"`; M1 `answer()` lacks route/steps mapping).

- [ ] **Step 3: Implement**

In `app/kmu_rag/config.py` change the line `DEFAULT_PRESET: str = "S0"` to:
```python
DEFAULT_PRESET: str = "S2"
```

Replace `app/kmu_rag/answer.py`:
```python
"""Headless entry point shared by the Streamlit UI, the eval harness and screenshot runs."""
from __future__ import annotations

import time
import uuid

from langchain_core.documents import Document

from kmu_rag import config as cfgmod
from kmu_rag.agents.graph import build_graph, initial_state
from kmu_rag.config import PipelineConfig, get_preset
from kmu_rag.types import ROLES, AnswerResult, Source

SNIPPET_CHARS = 400


def _to_source(index: int, doc: Document) -> Source:
    md = doc.metadata
    snippet = " ".join(doc.page_content.split())[:SNIPPET_CHARS]
    score = md.get("score")
    return Source(index=index, source_id=md.get("source_id", ""), type=md.get("source_type", "text"),
                  title=md.get("title") or md.get("source_id", ""), url=md.get("url"), snippet=snippet,
                  access_roles=list(md.get("access_roles") or []), entities=dict(md.get("entities") or {}),
                  score=float(score) if score is not None else None)


def answer(question: str, role: str = "user",
           config: PipelineConfig | str | None = None) -> AnswerResult:
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}; expected one of {ROLES}")
    if isinstance(config, PipelineConfig):
        cfg = config
    else:
        cfg = get_preset(config or cfgmod.DEFAULT_PRESET)
    graph = build_graph(cfg)
    t0 = time.perf_counter()
    final = graph.invoke(initial_state(question, role, cfg),
                         {"recursion_limit": 60, "run_name": f"answer:{cfg.name}",
                          "metadata": {"role": role, "preset": cfg.name}})
    latency_ms = int((time.perf_counter() - t0) * 1000)
    docs = final.get("documents", [])
    return AnswerResult(
        id=uuid.uuid4().hex,
        question=question,
        role=role,
        config_name=cfg.name,
        answer=final.get("generation", ""),
        route=final.get("route") or "internal",
        route_reason=final.get("route_reason") or ("Einzel-Agent: interne Wissensbasis"
                                                   if not cfg.agents else ""),
        sources=[_to_source(i, d) for i, d in enumerate(docs, start=1)],
        steps=list(final.get("steps", [])),
        runs=int(final.get("run", 0)),
        gave_up=bool(final.get("gave_up", False)),
        latency_ms=latency_ms,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_answer.py -q`
Expected: `4 passed`.

- [ ] **Step 5: Run the full suite**

Run: `uv run pytest -q`
Expected: all pass. If an M1 test of the old S0 graph or `answer()` asserted different step names or `DEFAULT_PRESET == "S0"`, update it to this milestone's contract (step names per index, default `S2`); delete M1 tests that duplicate `tests/agents/test_graph.py::test_s0_legacy_loop`.

- [ ] **Step 6: Commit**

```bash
git add app/kmu_rag/answer.py app/kmu_rag/config.py tests/test_answer.py tests/
git commit -m "feat: final answer() over the agent graph; default preset S2

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Live smoke test against Ollama and the Docker stack

**Files:**
- Create: `scripts/smoke_agents.py`

- [ ] **Step 1: Write the smoke script**

`scripts/smoke_agents.py`:
```python
"""Manual smoke test: one question per route against the live stack.

Run: PYTHONPATH=app uv run python scripts/smoke_agents.py
"""
from kmu_rag.answer import answer

CASES = [
    ("user", "How many sick days do employees get per year?"),
    ("user", "Wie hoch ist der Gesamtumsatz pro Produktkategorie in den Verkaufsdaten?"),
    ("manager", "Wie hoch sind die gesamten Ausgaben pro Lieferant?"),
    ("user", "Wie hoch sind die gesamten Ausgaben pro Lieferant?"),
    ("user", "Wie ist das Wetter heute in Innsbruck?"),
    ("user", "Wer ist der Geschäftsführer des Mondes?"),
]

for role, question in CASES:
    r = answer(question, role=role)
    print("=" * 100)
    print(f"[{role}] {question}")
    print(f"route={r.route} ({r.route_reason}) runs={r.runs} gave_up={r.gave_up} {r.latency_ms} ms")
    for s in r.steps:
        print(f"  - {s.name:14s} {s.ms:6d} ms  {s.detail}")
    print(f"ANSWER: {r.answer}")
    print("SOURCES: " + ", ".join(f"[{s.index}] {s.source_id}" for s in r.sources))
```

- [ ] **Step 2: Run it (requires `make up`, Ollama with `llama3.2:3b`, indexes synced)**

Run:
```bash
make up && make sync && PYTHONPATH=app uv run python scripts/smoke_agents.py | tee var/smoke_agents.txt
```
Expected (verify by reading the output, LLM wording varies):
- Q1: `route=internal`, sources include `file:HRPolicies_ElectricInc.pdf`.
- Q2: `route=data`, a `data_analysis` step with `ok` and a `csv:retail_sales_dataset.csv` source.
- Q3 (manager): `route=data`, source `csv:spend_analysis_dataset.csv`.
- Q4 (user): `spend_analysis_dataset.csv` is not in the user's catalog, so no `csv:spend_analysis_dataset.csv` source may appear and the answer must not contain spend figures. The agent either analyses a permitted dataset or fails and falls back to retrieval — both are acceptable; record which happened.
- Q5: `route=web` (needs internet for SearXNG; offline → "keine Ergebnisse").
- Q6: reflector rejects; after 3 runs `gave_up=True` and the German refusal — or accepted if the model honestly says it does not know (record which happened).

If a route is wrong, adjust the regexes in `manager.RULES` or the router prompt, add the failing question as a parametrized case in `tests/agents/test_manager.py`, re-run `uv run pytest -q`, and repeat this step.

- [ ] **Step 3: Commit**

```bash
git add scripts/smoke_agents.py app/kmu_rag/agents tests/agents
git commit -m "test: live smoke script for all agent routes

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

> **Milestone: Agents** - state must be checkpointed here before continuing.
