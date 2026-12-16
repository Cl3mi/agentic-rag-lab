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

import ast
import json
import logging
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pandas as pd
from langchain_core.documents import Document

from kmu_rag.access import AccessPolicy
from kmu_rag.agents.prompts import ANALYST_SYSTEM, block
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
REPAIR_TEMPERATURE = 0.3  # an identical retry is useless: repair attempts sample a little
_BLOCK_MARKERS = ("PermissionError", "nicht erlaubt", "Zugriff verweigert")
_FENCE_RE = re.compile(r"^```[A-Za-z]*[ \t]*\n?(.*?)\n?[ \t]*(?:```)?\s*$", re.DOTALL)
_TRAILING_JUNK = set(")]}\"'`;") | {" ", "\t", "\n", "\r"}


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


def resolve_target(datasets: list[Dataset], kind: str, target: object) -> Dataset | None:
    """Resolve the plan's ``target`` against THIS role's catalog only (never the full file list).

    Accepted spellings, tried in this order, each only if it yields exactly one dataset of the plan's
    kind: exact name, source_id (``csv:name`` / ``sql:table``), name without file extension
    (case-sensitive). Everything else (other roles' datasets, paths, ``..``) resolves to None.
    """
    if not isinstance(target, str) or not target:
        return None
    wanted = "csv" if kind == "pandas" else "sql"
    pool = [d for d in datasets if d.kind == wanted]
    for matches in ([d for d in pool if d.name == target],
                    [d for d in pool if d.source_id == target],
                    [d for d in pool if d.kind == "csv" and d.name.rsplit(".", 1)[0] == target
                     and "." in d.name]):
        if len(matches) == 1:
            return matches[0]
        if matches:  # ambiguous at this level: refuse rather than guess
            return None
    return None


def _assigns_result(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        targets: list[ast.AST] = []
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign, ast.NamedExpr)):
            targets = [node.target]
        for t in targets:
            if any(isinstance(n, ast.Name) and n.id == "result" for n in ast.walk(t)):
                return True
    return False


def ensure_result(code: str) -> str:
    """Rewrite a trailing bare expression to ``result = <expr>`` (small models forget the assignment).

    Code that already assigns ``result``, is not parseable, or does not end in an expression
    statement is returned unchanged. The sandbox's own checks run on the rewritten code.
    """
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    if not tree.body or _assigns_result(tree):
        return code
    last = tree.body[-1]
    if not isinstance(last, ast.Expr):
        return code
    if (isinstance(last.value, ast.Call) and isinstance(last.value.func, ast.Name)
            and last.value.func.id == "print"):
        return code
    tree.body[-1] = ast.copy_location(
        ast.Assign(targets=[ast.Name(id="result", ctx=ast.Store())], value=last.value), last)
    return ast.unparse(ast.fix_missing_locations(tree))


def _kind_of(dataset: Dataset) -> str:
    return "pandas" if dataset.kind == "csv" else "sql"


def _valid_targets_hint(datasets: list[Dataset]) -> str:
    lines = "\n".join(f'- {d.name}  → kind "{_kind_of(d)}"' for d in datasets)
    return ("target muss exakt einer dieser Namen sein, mit dem jeweils nötigen kind "
            f"(CSV = pandas, SQL-Tabelle = sql):\n{lines}")


def resolve_any(datasets: list[Dataset], kind: object, target: object) -> Dataset | None:
    """Resolve ``target`` inside THIS role's catalog across kinds; the dataset's own kind is authoritative.

    The LLM's ``kind`` only disambiguates (csv ``customers`` vs sql ``customers``): a match of the
    stated kind wins. Otherwise a unique match of the other kind is returned (the caller then reports
    the kind mismatch). Without a usable ``kind`` an ambiguous name resolves to None.
    """
    stated = str(kind).lower() if isinstance(kind, str) else ""
    if stated in ("pandas", "sql"):
        hit = resolve_target(datasets, stated, target)
        if hit is not None:
            return hit
    hits = [h for h in (resolve_target(datasets, "pandas", target),
                        resolve_target(datasets, "sql", target)) if h is not None]
    return hits[0] if len(hits) == 1 else None


def _balanced_extra_closers(code: str) -> bool:
    return any(code.count(c) > code.count(o) for o, c in ("()", "[]", "{}"))


def clean_code(kind: str, code: str) -> str:
    """Strip markdown fences, a leading ``python`` line, trailing ``;`` and (pandas only) surplus
    trailing closers/quotes that a small model appends. Repairs are used only if the result parses."""
    code = code.strip()
    fence = _FENCE_RE.match(code) if code.startswith("```") else None
    if fence:
        code = fence.group(1).strip()
    if kind == "sql":
        return code[:-1].rstrip() if code.endswith(";") else code
    if code.lower().startswith("python\n"):
        code = code[len("python\n"):].strip()
    if code.endswith(";"):
        code = code[:-1].rstrip()
    try:
        ast.parse(code)
        return code
    except SyntaxError:
        pass
    if not _balanced_extra_closers(code):
        return code
    candidate = code
    while candidate and candidate[-1] in _TRAILING_JUNK:
        candidate = candidate[:-1].rstrip()
        try:
            ast.parse(candidate)
            return candidate
        except SyntaxError:
            continue
    return code


def _mismatch_feedback(dataset: Dataset) -> str:
    if dataset.kind == "csv":
        return (f"Die Quelle {dataset.name} ist eine CSV-Datei: kind muss 'pandas' sein und der Code "
                "pandas mit df ... (Ergebnis in `result`) — SQL ist hier nicht zulässig.")
    return (f"Die Quelle {dataset.name} ist eine SQL-Tabelle: kind muss 'sql' sein, Code ist eine "
            f"einzelne SELECT-Anweisung über die Tabelle {dataset.name}.")


def _execute(plan: dict, datasets: list[Dataset]) -> tuple[SandboxResult, Dataset | None, str]:
    """Run a plan. Returns (result, dataset, code actually run)."""
    kind = str(plan.get("kind", "")).lower()
    raw_code = str(plan.get("code", ""))
    dataset = resolve_any(datasets, kind, plan.get("target"))  # THIS role's catalog only
    if dataset is None:
        return SandboxResult(False, "", TARGET_REFUSED_DE), None, raw_code
    if kind != _kind_of(dataset):  # the dataset decides; no execution, specific feedback
        return SandboxResult(False, "", _mismatch_feedback(dataset)), dataset, raw_code
    code = clean_code(kind, raw_code)
    pool = [d for d in datasets if d.kind == dataset.kind]
    if kind == "pandas":
        code = ensure_result(code)
        return run_python(code, {d.name: d.path for d in pool}, df_name=dataset.name), dataset, code
    return run_sql(code, dataset.path, allowed_tables={d.name for d in pool}), dataset, code


def _document(dataset: Dataset, plan: dict, code: str, output: str) -> Document:
    return Document(
        page_content=(f"Auswertung von {dataset.name} ({plan.get('kind')})\n"
                      f"Code:\n{code}\n\nErgebnis:\n{output}"),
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
    user = (f"DATENQUELLEN:\n{block('DATENQUELLEN', sources_text)}\n\n{_valid_targets_hint(datasets)}\n\nFRAGE: {question}")
    chat = get_chat(json_mode=True)
    plan = invoke_json(chat, ANALYST_SYSTEM, user, {})
    result, dataset, code = SandboxResult(False, "", "Kein Plan"), None, ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        result, dataset, code = _execute(plan, datasets)
        if result.ok and dataset is not None:
            return AnalysisOutcome(True, _document(dataset, plan, code, result.output), dataset.source_id,
                                   str(plan.get("kind")), code, result.output, None, attempt)
        if attempt < MAX_ATTEMPTS:
            error = result.error
            if error == TARGET_REFUSED_DE:  # only this role's catalog names, never anything else
                error = f"{error} {_valid_targets_hint(datasets)}"
            repair_chat = get_chat(json_mode=True, temperature=REPAIR_TEMPERATURE)
            plan = invoke_json(repair_chat, ANALYST_SYSTEM,
                               f"{user}\n\nVORHERIGER VERSUCH (exakt so geliefert, NICHT erneut senden):\n"
                               f"{json.dumps(plan, ensure_ascii=False)}\n"
                               f"FEHLER: {error}\n"
                               "Liefere einen ANDEREN, korrigierten Plan: beachte den Fehler genau, "
                               'verwende das vorgegebene kind und gib "code" als einen einzigen String '
                               "ohne überzählige Klammern zurück.", {})
    blocked = _is_blocked(result.error)
    return AnalysisOutcome(
        False, None, dataset.source_id if dataset else None,
        str(plan.get("kind")) if plan else None, code, result.output,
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
    out: dict = {"documents": docs}
    if not outcome.ok:
        out["data_failed"] = True
    return {**out,
            "steps": add_step(state, "data_analysis", detail, timer, ok=outcome.ok,
                              dataset=outcome.dataset, kind=outcome.kind, code=outcome.code,
                              attempts=outcome.attempts, technical_error=outcome.technical_error)}
