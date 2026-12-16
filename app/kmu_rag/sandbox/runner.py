"""Best-effort sandbox for LLM-generated pandas code and SQL.

Python (``run_python``) runs in a separate interpreter (``-I``) with several stacked layers:

1. AST allow-list in the parent: only a small set of imports (pandas, numpy, math, ...), no
   dunder/underscore attributes, no ``eval``/``exec``/``compile``/``open``/``getattr``/``type``,
   no class definitions, no file/network/pickle helpers of pandas/numpy (``read_*``, ``to_csv``,
   ``np.load`` ...), no string constants containing ``__`` (closes ``str.format`` attribute walks).
2. Child process: minimal environment (no API keys / tokens), empty temp dir as cwd, restricted
   ``__builtins__`` (no ``open``/``eval``/``getattr``...) with an import whitelist, datasets
   pre-loaded into DataFrames (``dfs``/``df``), user ``print`` output swallowed.
3. Runtime audit hook (``sys.addaudithook``, cannot be removed from Python): denies sockets,
   subprocess/exec/fork, file writes/removals, ``ctypes`` and reads of any file outside the
   interpreter's library directories and the explicitly passed dataset files.
4. rlimits: address space (headroom above the loaded interpreter), CPU time, file size, no new
   processes; wall-clock timeout in the parent; stdout/stderr captured via size-limited files.

SQL (``run_sql``) opens the SQLite file read-only (``mode=ro``), accepts a single SELECT
(``check_select``), installs an ``authorizer`` that only permits reads of an explicit
``allowed_tables`` set (subqueries, JOINs, CTEs, views, ``sqlite_master``, PRAGMA, ATTACH,
``load_extension`` are all denied by the authorizer, not by text matching), caps SQL/value
sizes and aborts runaway queries with a progress handler.

LIMITS (honest): this is a prototype-level sandbox, NOT a security boundary against a determined
attacker. It lives inside the same OS user/kernel, relies on CPython introspection being
reachable only through blocked names, and the audit hook still allows reading the interpreter's
library directories. For hostile code use a container/VM/seccomp jail. Defence in depth only:
the role whitelist (``AccessPolicy`` / ``allowed_tables``) is the real RBAC layer, and
``allowed_tables`` must always be computed from the caller's role, never from LLM output.
"""
from __future__ import annotations

import ast
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePath

MAX_CODE_CHARS = 20_000
MAX_SQL_CHARS = 10_000
MAX_OUTPUT_CHARS = 4000
_MEM_HEADROOM_BYTES = 1024 * 1024 * 1024
_MAX_STDIO_BYTES = 1024 * 1024


@dataclass
class SandboxResult:
    ok: bool
    output: str
    error: str | None


# ---------------------------------------------------------------------------- python: AST check

ALLOWED_IMPORTS = frozenset({
    "pandas", "numpy", "math", "statistics", "datetime", "re", "collections", "itertools",
})
_FORBIDDEN_NAMES = frozenset({
    "eval", "exec", "compile", "open", "input", "breakpoint", "getattr", "setattr", "delattr",
    "globals", "locals", "vars", "dir", "type", "object", "super", "classmethod", "staticmethod",
    "property", "memoryview", "help", "exit", "quit", "copyright", "credits", "license",
})
_FORBIDDEN_ATTRS = frozenset({
    # module / frame escape hatches
    "io", "os", "sys", "subprocess", "builtins", "importlib", "ctypes", "ctypeslib", "f2py",
    "distutils", "sysconfig", "shutil", "pickle", "marshal", "inspect", "types", "typing",
    "compat", "core", "lib", "util", "api", "testing", "mro", "gi_frame", "gi_code", "f_globals",
    "f_builtins", "f_locals", "f_back", "tb_frame", "tb_next", "cr_frame", "ag_frame",
    "func_globals", "with_traceback",
    # string evaluation inside pandas
    "eval", "query",
    # file / network I/O of pandas and numpy (read_* is handled by prefix)
    "to_csv", "to_pickle", "to_excel", "to_json", "to_parquet", "to_sql", "to_hdf", "to_feather",
    "to_orc", "to_stata", "to_html", "to_latex", "to_markdown", "to_clipboard", "to_xml", "to_gbq",
    "load", "loads", "save", "savez", "savez_compressed", "savetxt", "loadtxt", "genfromtxt",
    "fromfile", "tofile", "memmap", "fromregex", "DataSource", "open_memmap",
})
_FORBIDDEN_NODES = (ast.ClassDef, ast.AsyncFunctionDef, ast.AsyncFor, ast.AsyncWith, ast.Await)


def _check_import_names(names: Iterable[str], lineno: int) -> str | None:
    for name in names:
        parts = name.split(".")
        if parts[0] not in ALLOWED_IMPORTS or any(
                p.startswith("_") or p in _FORBIDDEN_ATTRS for p in parts[1:]):
            return f"Import '{name}' (Zeile {lineno})"
    return None


def check_python(code: str) -> str | None:
    """Return a German error message if ``code`` violates the allow-list, else None."""
    if len(code) > MAX_CODE_CHARS:
        return f"SyntaxError: Code ist zu lang (mehr als {MAX_CODE_CHARS} Zeichen)"
    try:
        tree = ast.parse(code, "<analyse>", "exec")
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        return f"SyntaxError: {type(exc).__name__}: {str(exc)[:200]}"
    problem: str | None = None
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if isinstance(node, _FORBIDDEN_NODES):
            problem = f"Konstrukt {type(node).__name__} (Zeile {line})"
        elif isinstance(node, ast.Import):
            problem = _check_import_names((a.name for a in node.names), line)
        elif isinstance(node, ast.ImportFrom):
            problem = (f"Import (Zeile {line})" if node.level or not node.module
                       else _check_import_names([node.module], line)
                       or _check_import_names(
                           (f"{node.module}.{a.name}" for a in node.names if a.name != "*"), line)
                       or ("Import * (Zeile %d)" % line if any(a.name == "*" for a in node.names) else None))
        elif isinstance(node, ast.Name):
            if node.id.startswith("__") or node.id in _FORBIDDEN_NAMES:
                problem = f"Name '{node.id}' (Zeile {line})"
        elif isinstance(node, ast.Attribute):
            a = node.attr
            if a.startswith("_") or a.startswith("read_") or a in _FORBIDDEN_ATTRS:
                problem = f"Attribut '{a}' (Zeile {line})"
        elif isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
            text = node.value if isinstance(node.value, str) else node.value.decode("latin-1")
            if "__" in text:
                problem = f"Zeichenkette mit '__' (Zeile {line})"
        if problem:
            return f"PermissionError: In der Analyse-Sandbox nicht erlaubt: {problem}"
    return None


# ---------------------------------------------------------------------------- python: child

_CHILD = r'''
import builtins, io, json, os, resource, sys, sysconfig

_spec = json.load(open(sys.argv[1], encoding="utf-8"))
_timeout = int(_spec["timeout_s"])
os.chdir(_spec["cwd"])

def _lim(which, value):
    try:
        resource.setrlimit(which, (value, value))
    except (ValueError, OSError):
        pass

_lim(resource.RLIMIT_CORE, 0)
_lim(resource.RLIMIT_CPU, _timeout + 5)
_lim(resource.RLIMIT_FSIZE, _spec["max_file_bytes"])

import numpy as np
import pandas as pd
import math, statistics, datetime, re, collections, itertools  # warm the lazy imports

_data_paths = set()
dfs = {}
for _name, _path in _spec["csv_paths"].items():
    _data_paths.add(os.path.realpath(_path))
    dfs[_name] = pd.read_csv(_path)
_df_name = _spec.get("df_name")
if _df_name is not None:
    df = dfs[_df_name]
else:
    df = next(iter(dfs.values())) if len(dfs) == 1 else None

# memory ceiling: what is loaded now plus a fixed headroom
with open("/proc/self/statm") as _f:
    _vm = int(_f.read().split()[0]) * resource.getpagesize()
_lim(resource.RLIMIT_AS, _vm + _spec["mem_headroom"])
_lim(resource.RLIMIT_NPROC, 0)

_roots = set()
for _p in list(sysconfig.get_paths().values()) + [sys.prefix, sys.base_prefix, sys.exec_prefix]:
    if _p and os.path.isdir(_p):
        _roots.add(os.path.realpath(_p))
_roots |= {"/usr/share/zoneinfo"}
_roots = tuple(r.rstrip("/") + "/" for r in _roots)
_cwd = os.path.realpath(_spec["cwd"])
_files_ok = {"/etc/localtime", "/dev/null", "/dev/urandom", "/dev/random"} | _data_paths
_WRITE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
_realpath = os.path.realpath
_DENY_PREFIX = ("socket.", "subprocess.", "os.exec", "os.spawn", "os.posix_spawn", "os.fork",
                "os.kill", "os.system", "os.remove", "os.rename", "os.rmdir", "os.mkdir",
                "os.chmod", "os.chown", "os.link", "os.symlink", "os.truncate", "os.utime",
                "os.mkfifo", "os.mknod", "os.chdir", "os.chroot", "os.setxattr", "shutil.",
                "ctypes.", "pty.", "sqlite3.", "urllib.", "http.", "ftplib.", "smtplib.",
                "telnetlib.", "webbrowser.", "tempfile.", "glob.", "pickle.", "code.",
                "msvcrt.", "winreg.", "syslog.", "resource.setrlimit", "os.setuid", "os.setgid")

def _allowed_read(path):
    if isinstance(path, bytes):
        path = os.fsdecode(path)
    if not isinstance(path, str):
        return False
    real = _realpath(path)
    return real in _files_ok or real.startswith(_roots) or real.startswith(_cwd + "/") or real == _cwd

def _hook(event, args):
    if event == "open":
        path, mode, flags = args
        if (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
                isinstance(flags, int) and flags & _WRITE):
            raise PermissionError("Schreibzugriff ist in der Analyse-Sandbox nicht erlaubt")
        if not _allowed_read(path):
            raise PermissionError("Dateizugriff ist in der Analyse-Sandbox nicht erlaubt")
    elif event in ("os.listdir", "os.scandir"):
        path = args[0] if args and args[0] is not None else "."
        if not _allowed_read(path):
            raise PermissionError("Verzeichniszugriff ist in der Analyse-Sandbox nicht erlaubt")
    elif event.startswith(_DENY_PREFIX):
        raise PermissionError("Aktion %s ist in der Analyse-Sandbox nicht erlaubt" % event)

sys.addaudithook(_hook)

_real_import = builtins.__import__
_ALLOWED_IMPORTS = frozenset(_spec["allowed_imports"])

def _safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level != 0 or name.split(".")[0] not in _ALLOWED_IMPORTS:
        raise PermissionError("Import '%s' ist in der Analyse-Sandbox nicht erlaubt" % name)
    return _real_import(name, globals, locals, fromlist, level)

_SAFE = {n: getattr(builtins, n) for n in (
    "abs all any ascii bin bool bytes callable chr complex dict divmod enumerate filter float "
    "format frozenset hash hex int isinstance issubclass iter len list map max min next oct ord "
    "pow print range repr reversed round set slice sorted str sum tuple zip "
    "True False None Ellipsis NotImplemented "
    "BaseException Exception ArithmeticError AssertionError AttributeError IndexError KeyError "
    "LookupError NameError OverflowError PermissionError RuntimeError StopIteration TypeError "
    "ValueError ZeroDivisionError MemoryError RecursionError").split()}
_SAFE["__import__"] = _safe_import
_SAFE["__build_class__"] = None

_ns = {"__builtins__": _SAFE, "pd": pd, "np": np, "dfs": dfs, "df": df}
_real_stdout = sys.stdout
try:
    sys.stdout = io.StringIO()
    exec(compile(_spec["code"], "<analyse>", "exec"), _ns)
    sys.stdout = _real_stdout
    _result = _ns.get("result")
    if _result is None:
        raise ValueError("Der Code muss eine Variable 'result' setzen.")
    _text = _result.to_string(max_rows=50) if hasattr(_result, "to_string") else str(_result)
    _real_stdout.write(_text[:_spec["max_output"]])
    _real_stdout.flush()
except BaseException as _exc:
    sys.stdout = _real_stdout
    _msg = " ".join(str(_exc).split())[:300]
    sys.stderr.write("%s: %s\n" % (type(_exc).__name__, _msg))
    sys.stderr.flush()
    os._exit(1)
'''


def _child_env(tmp: str) -> dict[str, str]:
    """Minimal environment: nothing from the parent (API keys, tokens) is inherited."""
    return {
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "LC_ALL": "C.UTF-8",
        "HOME": tmp,
        "OPENBLAS_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
    }


def _run_child(code: str, csv_paths: dict[str, Path], timeout_s: int, validate: bool = True,
               df_name: str | None = None) -> SandboxResult:
    """Run ``code`` in the child interpreter. ``validate=False`` is for tests of the runtime layer."""
    if validate:
        problem = check_python(code)
        if problem:
            return SandboxResult(False, "", problem)
    if df_name is not None and df_name not in csv_paths:
        return SandboxResult(False, "", f"Datensatz nicht gefunden: {df_name}")
    resolved = {name: Path(p).resolve() for name, p in csv_paths.items()}
    missing = [n for n, p in resolved.items() if not p.is_file()]
    if missing:
        return SandboxResult(False, "", f"Datensatz nicht gefunden: {', '.join(sorted(missing))}")
    with tempfile.TemporaryDirectory(prefix="kmu-sandbox-") as tmp:
        work = Path(tmp) / "work"
        work.mkdir()
        script = Path(tmp) / "sandbox_main.py"
        script.write_text(_CHILD, encoding="utf-8")
        spec = Path(tmp) / "spec.json"
        spec.write_text(json.dumps({
            "code": code,
            "csv_paths": {n: str(p) for n, p in resolved.items()},
            "cwd": str(work),
            "timeout_s": timeout_s,
            "df_name": df_name,
            "max_file_bytes": _MAX_STDIO_BYTES,
            "mem_headroom": _MEM_HEADROOM_BYTES,
            "max_output": MAX_OUTPUT_CHARS,
            "allowed_imports": sorted(ALLOWED_IMPORTS),
        }), encoding="utf-8")
        out_path, err_path = Path(tmp) / "stdout.txt", Path(tmp) / "stderr.txt"
        with open(out_path, "wb") as out, open(err_path, "wb") as err:
            try:
                proc = subprocess.run(
                    [sys.executable, "-I", str(script), str(spec)], cwd=work, env=_child_env(tmp),
                    stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=timeout_s,
                    close_fds=True, start_new_session=True)
            except subprocess.TimeoutExpired:
                return SandboxResult(False, "", f"Zeitlimit von {timeout_s} s überschritten")
        stdout = out_path.read_bytes()[:MAX_OUTPUT_CHARS * 4].decode("utf-8", "replace").strip()
        stderr = err_path.read_bytes()[-4000:].decode("utf-8", "replace").strip()
    if proc.returncode != 0:
        if proc.returncode in (-24, -9):  # SIGXCPU / SIGKILL: CPU-time rlimit
            return SandboxResult(False, "", f"Zeitlimit von {timeout_s} s überschritten")
        lines = stderr.splitlines() or [f"Unbekannter Fehler (Exit-Code {proc.returncode})"]
        return SandboxResult(False, stdout, lines[-1][:400])
    return SandboxResult(True, stdout[:MAX_OUTPUT_CHARS], None)


def run_python(code: str, csv_paths: dict[str, Path], timeout_s: int = 20, *,
               df_name: str | None = None) -> SandboxResult:
    """Run pandas code over ``csv_paths`` (``dfs[name]``). Needs ``result``.

    ``df`` is ``dfs[df_name]`` if given, else the only dataset if exactly one, else None.
    """
    return _run_child(code, csv_paths, timeout_s, validate=True, df_name=df_name)


# ---------------------------------------------------------------------------- dataset paths

def resolve_dataset_path(recorded: str, data_dir: Path) -> Path | None:
    """Map a recorded (possibly host- or container-absolute) path to a file inside ``data_dir``.

    Only the basename is used (index metadata is environment-specific: ``/home/..`` on the host,
    ``/app/data/..`` in the container). Looks in ``structured/`` then ``data_dir`` then below it;
    results that resolve (symlinks!) outside ``data_dir`` are rejected.
    """
    name = PurePath(str(recorded).replace("\\", "/")).name
    if not name or name in {".", ".."}:
        return None
    base = Path(data_dir).resolve()
    candidates = [base / "structured" / name, base / name]
    candidates += sorted(base.rglob(name)) if base.is_dir() else []
    for cand in candidates:
        if cand.is_file():
            real = cand.resolve()
            if real.is_relative_to(base):
                return real
    return None


# ---------------------------------------------------------------------------- sql

_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|pragma|vacuum|reindex)\b"
    r"|\breplace\b(?!\s*\()",  # replace(...) is the string function; REPLACE INTO has no '('
    re.IGNORECASE)
_DENIED_FUNCTIONS = frozenset({"load_extension", "fts3_tokenizer", "readfile", "writefile", "edit"})
# SQLite lexer tokens that may hide keywords / ';': string literals, quoted identifiers
# ("..." `...` [...]), line and block comments. Matching them left to right mirrors the lexer, so a
# quote inside e.g. [a'b] is consumed as part of the identifier. Anything unterminated does not
# match and stays visible to the checks (stricter, never looser).
_LEXEMES = re.compile(
    r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|`(?:[^`]|``)*`|\[[^\]]*\]|--[^\n]*|/\*.*?\*/", re.DOTALL)
DENIED_TEXT = "Zugriff verweigert oder Tabelle unbekannt"
_NAME_ERRORS = ("no such table", "no such column", "ambiguous column name")


def check_select(sql: str) -> str | None:
    """Cheap text pre-check. The authorizer + read-only connection remain the real guards."""
    statement = sql.strip().rstrip(";").strip()
    bare = _LEXEMES.sub(" ", statement)
    if ";" in bare:
        return "Nur eine einzelne Anweisung ist erlaubt"
    if not re.match(r"^(select|with)\b", bare.lstrip(), re.IGNORECASE):
        return "Nur SELECT-Abfragen sind erlaubt"
    if _FORBIDDEN.search(bare):
        return "Nur lesende SELECT-Abfragen sind erlaubt"
    return None


_STRIP = re.compile(r"'(?:[^']|'')*'|--[^\n]*|/\*.*?\*/", re.DOTALL)
_CTE_DECL = re.compile(
    r"[\"`\[]?(\w+)[\"`\]]?\s*(?:\([^()]*\))?\s*\bas\s*(?:(?:not\s+)?materialized\s*)?\(", re.IGNORECASE)


def _cte_names(statement: str) -> set[str]:
    """Names declared as CTEs (``name [(cols)] AS (``), ignoring string literals and comments."""
    return {m.group(1).lower() for m in _CTE_DECL.finditer(_STRIP.sub(" ", statement))}


def _idents(text: str) -> set[str]:
    """Lower-cased identifier-ish tokens of ``text`` (quotes/brackets removed)."""
    return {t.lower() for t in re.findall(r"\w+", text.replace("\"", " ").replace("`", " "))}


def _format_rows(columns: list[str], rows: list[tuple]) -> str:
    def cell(v: object) -> str:
        text = "" if v is None else str(v)
        return text if len(text) <= 200 else text[:200] + "…"

    lines = [" | ".join(columns)]
    lines += [" | ".join(cell(v) for v in row) for row in rows[:50]]
    if len(rows) > 50:
        lines.append("… (weitere Zeilen abgeschnitten)")
    return "\n".join(lines)


def _connect_readonly(db_path: Path) -> sqlite3.Connection:
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    for limit, value in (
            (sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000), (sqlite3.SQLITE_LIMIT_SQL_LENGTH, MAX_SQL_CHARS),
            (sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 50), (sqlite3.SQLITE_LIMIT_COMPOUND_SELECT, 10),
            (sqlite3.SQLITE_LIMIT_LIKE_PATTERN_LENGTH, 100), (sqlite3.SQLITE_LIMIT_ATTACHED, 0)):
        conn.setlimit(limit, value)
    return conn


def run_sql(sql: str, db_path: Path, *, allowed_tables: Iterable[str], timeout_s: int = 20) -> SandboxResult:
    """Run one SELECT read-only; only tables in ``allowed_tables`` (case-insensitive) are readable."""
    error = check_select(sql)
    if error:
        return SandboxResult(False, "", error)
    if len(sql) > MAX_SQL_CHARS:
        return SandboxResult(False, "", "SQL-Abfrage ist zu lang")
    statement = sql.strip().rstrip(";").strip()
    allowed = {str(t).lower() for t in allowed_tables}
    denied: list[str] = []

    def authorizer(action, arg1, arg2, dbname, source):
        if action == sqlite3.SQLITE_SELECT or action == sqlite3.SQLITE_RECURSIVE:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ:
            table = (arg1 or "").lower()
            if table in allowed:
                return sqlite3.SQLITE_OK
            # Reads of names that are neither a real table nor an engine-internal/virtual table
            # but a CTE declared in this very statement (recursive self-references show up as
            # READ events) are fine. The authorizer cannot tell them apart by database name.
            if (table in cte_names and table not in real_names and table not in vtab_modules
                    and not table.startswith(("sqlite_", "pragma_"))):
                return sqlite3.SQLITE_OK
            denied.append(arg1 or "?")
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_FUNCTION:
            if (arg2 or "").lower() in _DENIED_FUNCTIONS:
                denied.append(f"Funktion {arg2}")
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        denied.append(f"Aktion {action}")
        return sqlite3.SQLITE_DENY

    cte_names = _cte_names(statement)
    real_names: set[str] = set()
    vtab_modules: set[str] = set()
    deadline = time.monotonic() + timeout_s
    conn: sqlite3.Connection | None = None
    try:
        conn = _connect_readonly(db_path)
        conn.execute("PRAGMA query_only = ON")
        real_names = {r[0].lower() for r in conn.execute(
            "SELECT name FROM sqlite_master UNION SELECT name FROM sqlite_temp_master")}
        vtab_modules = {r[0].lower() for r in conn.execute("PRAGMA module_list")}
        conn.set_authorizer(authorizer)
        conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 1000)
        cursor = conn.execute(statement)
        rows = cursor.fetchmany(51)
        columns = [d[0] for d in cursor.description or []]
    except (sqlite3.Error, sqlite3.Warning, OverflowError, ValueError) as exc:
        message = str(exc)
        # Denials and name-resolution errors share ONE text, whether the table exists or not:
        # otherwise error wording is an existence oracle for tables outside the role's scope.
        if denied or "no such table" in message.lower():
            return SandboxResult(False, "", DENIED_TEXT)
        if "interrupted" in message:
            return SandboxResult(False, "", f"Zeitlimit von {timeout_s} s überschritten")
        forbidden_real = real_names - allowed - cte_names
        if (_idents(statement) | _idents(message)) & forbidden_real:
            return SandboxResult(False, "", DENIED_TEXT)
        if any(e in message.lower() for e in _NAME_ERRORS) and "." in message.split(":", 1)[-1]:
            return SandboxResult(False, "", DENIED_TEXT)  # qualified name, e.g. an alias probe
        return SandboxResult(False, "", f"SQL-Fehler: {message}")
    finally:
        if conn is not None:
            conn.close()
    return SandboxResult(True, _format_rows(columns, rows), None)
