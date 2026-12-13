"""Data Analysis Agent: LLM writes pandas code (CSV) or a SELECT (SQLite); runs in the sandbox.

Replaces PandasAI from the Zwischenbericht: same function, fewer dependencies, works with the
small local model. RBAC (the security-critical part):

- ``catalog(role)`` is the ONLY source of what the LLM may see and touch. It is built from files
  present in ``data_dir/structured`` and filtered by ``AccessPolicy.allows(role, source_id)``.
  Forbidden datasets never reach the prompt (no schema, no sample rows) or the sandbox.
- The plan's ``target`` must match a catalog entry exactly; anything else is refused unexecuted.
- pandas plans get only the role's CSVs (``dfs``); SQL plans get ``allowed_tables`` computed from
  the role's catalog, never from LLM output.
"""
from __future__ import annotations

import json
import logging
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
from kmu_rag.sandbox.runner import SandboxResult, resolve_dataset_path, run_python, run_sql
from kmu_rag.settings import get_settings
from kmu_rag.types import ROLES

log = logging.getLogger(__name__)

DB_NAME = "electronic_inc.db"
MAX_ATTEMPTS = 2
GENERIC_BLOCKED_DE = ("Die Auswertung wurde von der Sandbox blockiert "
                      "(nicht erlaubter Zugriff oder nicht erlaubte Operation).")
TARGET_REFUSED_DE = "Die gewählte Datenquelle ist für diese Rolle nicht freigegeben."
_BLOCK_MARKERS = ("PermissionError", "nicht erlaubt", "Zugriff auf Tabelle")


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
    error: str | None  # safe to show to the user (generic for blocked constructs)
    attempts: int
    technical_error: str | None = None  # raw sandbox error, for step data / debugging only


def _csv_schema(path: Path) -> str:
    df = pd.read_csv(path, nrows=200)
    columns = ", ".join(f"{c} ({df[c].dtype})" for c in df.columns)
    return f"Spalten: {columns}\nBeispielzeilen:\n{df.head(3).to_csv(index=False)}"


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _sql_schemas(db: Path) -> list[tuple[str, str]]:
    conn = sqlite3.connect(f"file:{db.resolve()}?mode=ro", uri=True)
    try:
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        out = []
        for table in tables:
            cols = conn.execute(f"PRAGMA table_info({_quote(table)})").fetchall()
            col_text = ", ".join(f"{c[1]} ({c[2]})" for c in cols)
            rows = conn.execute(f"SELECT * FROM {_quote(table)} LIMIT 3").fetchall()
            sample = "\n".join(" | ".join(str(v) for v in row) for row in rows)
            out.append((table, f"Spalten: {col_text}\nBeispielzeilen:\n{sample}"))
        return out
    finally:
        conn.close()


def catalog(role: str) -> list[Dataset]:
    """Datasets of ``data_dir/structured`` the role may use. Schemas are only read for allowed ones."""
    if role not in ROLES:
        raise ValueError(f"Unbekannte Rolle: {role!r}")
    data_dir = get_settings().data_dir
    structured = data_dir / "structured"
    policy = AccessPolicy.load()
    datasets: list[Dataset] = []
    if not structured.is_dir():
        return datasets
    for path in sorted(structured.glob("*.csv")):
        source_id = f"csv:{path.name}"
        if not policy.allows(role, source_id):
            continue
        safe = resolve_dataset_path(path.name, data_dir)  # rejects symlinks leaving data_dir
        if safe is None or safe.parent != structured.resolve():
            continue
        try:
            datasets.append(Dataset(source_id, "csv", path.name, safe, _csv_schema(safe)))
        except (OSError, ValueError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
            log.warning("CSV %s not usable for analysis: %s", path.name, exc)
    db = resolve_dataset_path(DB_NAME, data_dir)
    if db is not None and db.parent == structured.resolve():
        try:
            tables = _sql_schemas(db)
        except sqlite3.Error as exc:
            log.warning("SQLite %s not usable for analysis: %s", DB_NAME, exc)
            tables = []
        for table, schema in tables:
            source_id = f"sql:{table}"
            if policy.allows(role, source_id):
                datasets.append(Dataset(source_id, "sql", table, db, schema))
    return datasets


def _is_blocked(error: str | None) -> bool:
    return bool(error) and any(m in error for m in _BLOCK_MARKERS)


def _execute(plan: dict, datasets: list[Dataset]) -> tuple[SandboxResult, Dataset | None]:
    kind = str(plan.get("kind", "")).lower()
    target = plan.get("target")
    code = str(plan.get("code", ""))
    if kind not in ("pandas", "sql"):
        return SandboxResult(False, "", f"Unbekannte Art der Auswertung: {kind!r}"), None
    wanted = "csv" if kind == "pandas" else "sql"
    pool = [d for d in datasets if d.kind == wanted]
    dataset = next((d for d in pool if isinstance(target, str) and d.name == target), None)
    if dataset is None:  # exact match against THIS role's catalog, no fallbacks
        return SandboxResult(False, "", TARGET_REFUSED_DE), None
    if kind == "pandas":
        return run_python(code, {d.name: d.path for d in pool}, df_name=dataset.name), dataset
    return run_sql(code, dataset.path, allowed_tables={d.name for d in pool}), dataset


def _document(dataset: Dataset, plan: dict, output: str) -> Document:
    return Document(
        page_content=(f"Auswertung von {dataset.name} ({plan.get('kind')})\n"
                      f"Code:\n{plan.get('code', '')}\n\nErgebnis:\n{output}"),
        metadata={
            "source_id": dataset.source_id, "source_type": dataset.kind, "title": dataset.name,
            "url": None, "access_roles": AccessPolicy.load().roles_for(dataset.source_id),
            "chunk_id": f"{dataset.source_id}#analysis", "heading_path": "", "entities": {},
            "page": None})


def run_analysis(question: str, role: str) -> AnalysisOutcome:
    datasets = catalog(role)  # raises ValueError for unknown roles
    if not datasets:
        return AnalysisOutcome(False, None, None, None, "", "",
                               "Keine für diese Rolle freigegebenen Datenquellen", 0)
    sources_text = "\n\n".join(f"### {d.name} (Typ: {d.kind})\n{d.schema}" for d in datasets)
    user = f"DATENQUELLEN:\n{sources_text}\n\nFRAGE: {question}"
    chat = get_chat(json_mode=True)
    plan = invoke_json(chat, ANALYST_SYSTEM, user, {})
    result, dataset = SandboxResult(False, "", "Kein Plan"), None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        result, dataset = _execute(plan, datasets)
        if result.ok and dataset is not None:
            return AnalysisOutcome(True, _document(dataset, plan, result.output), dataset.source_id,
                                   str(plan.get("kind")), str(plan.get("code", "")), result.output,
                                   None, attempt)
        if attempt < MAX_ATTEMPTS:
            plan = invoke_json(chat, ANALYST_SYSTEM,
                               f"{user}\n\nVORHERIGER VERSUCH:\n{json.dumps(plan, ensure_ascii=False)}\n"
                               f"FEHLER: {result.error}\nKorrigiere die Auswertung.", {})
    blocked = _is_blocked(result.error)
    return AnalysisOutcome(
        False, None, dataset.source_id if dataset else None,
        str(plan.get("kind")) if plan else None, str(plan.get("code", "")), result.output,
        GENERIC_BLOCKED_DE if blocked else result.error, MAX_ATTEMPTS, technical_error=result.error)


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
                              attempts=outcome.attempts, technical_error=outcome.technical_error)}
