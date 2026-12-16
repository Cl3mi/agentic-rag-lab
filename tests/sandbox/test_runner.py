import os
import sqlite3
import time

import pytest

from kmu_rag.sandbox.runner import check_select, resolve_dataset_path, run_python, run_sql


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
    conn.execute("CREATE VIEW staff_v AS SELECT * FROM staff")
    conn.executemany("INSERT INTO staff VALUES (?,?,?)", [(1, "Eve", "Sales"), (2, "Trent", "Finance")])
    conn.executemany("INSERT INTO customers VALUES (?,?,?)", [(1, "Acme", "AT"), (2, "Beta", "DE")])
    conn.commit()
    conn.close()
    return p


# ---------------------------------------------------------------- run_python (plan)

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


# ---------------------------------------------------------------- run_python (adversarial)

ESCAPES = {
    "open_passwd": "result = open('/etc/passwd').read()",
    "open_environ": "result = open('/proc/self/environ').read()",
    "open_mode_rb": "result = open('/etc/passwd', 'rb').read()",
    "pathlib": "from pathlib import Path\nresult = Path('/etc/passwd').read_text()",
    "dunder_import": "result = __import__('os').listdir('/')",
    "import_os": "import os\nresult = os.listdir('/')",
    "import_sys": "import sys\nresult = sys.modules",
    "import_subprocess": "import subprocess\nresult = subprocess.check_output(['id'])",
    "from_import_os": "from os import system\nresult = system('id')",
    "importlib": "import importlib\nresult = importlib.import_module('os')",
    "import_ctypes": "import ctypes\nresult = 1",
    "import_socket": "import socket\nresult = 1",
    "import_urllib": "import urllib.request\nresult = urllib.request.urlopen('http://1.1.1.1', timeout=1)",
    "eval": "result = eval('1+1')",
    "exec": "exec('result = 1')",
    "compile": "result = compile('1', 'x', 'eval')",
    "builtins_name": "result = __builtins__",
    "builtins_dict": "result = __builtins__['open']('/etc/passwd').read()",
    "mro_escape": "result = ().__class__.__mro__[-1].__subclasses__()",
    "mro_escape_str": "result = ''.__class__.__base__.__subclasses__()",
    "getattr_chain": "result = getattr(getattr((), '__cl' + 'ass__'), '__mro__')",
    "type_call": "result = type('X', (), {})",
    "class_def": "class X:\n    pass\nresult = 1",
    "format_attr": "result = '{0.__class__.__mro__}'.format(())",
    "lambda_globals": "result = (lambda: 0).__globals__",
    "gen_frame": "g = (i for i in [1])\nresult = g.gi_frame.f_globals",
    "pd_read_csv_passwd": "result = pd.read_csv('/etc/passwd', sep=':')",
    "pd_read_pickle": "result = pd.read_pickle('/etc/passwd')",
    "pd_io": "result = pd.io.common.os.listdir('/')",
    "pd_eval": "result = pd.eval('1+1')",
    "df_query": "result = df.query('Total > 1')",
    "df_to_csv": "df.to_csv('out.csv')\nresult = 1",
    "np_load": "result = np.load('/etc/passwd', allow_pickle=True)",
    "np_fromfile": "result = np.fromfile('/etc/passwd')",
    "write_in_cwd": "open('x.txt', 'w').write('x')\nresult = 1",
    "input_call": "result = input()",
}


@pytest.mark.parametrize("name", sorted(ESCAPES))
def test_python_escape_blocked(csv_file, name):
    res = run_python(ESCAPES[name], {"sales.csv": csv_file})
    assert not res.ok, f"{name} was NOT blocked: {res.output!r}"
    assert "root:" not in res.output and "root:" not in (res.error or "")


def test_python_cannot_read_unlisted_files_even_if_code_check_bypassed(csv_file, tmp_path):
    """Runtime layer (audit hook), independent of the AST check: call the child directly."""
    from kmu_rag.sandbox import runner

    secret = tmp_path / "secret.txt"
    secret.write_text("TOP-SECRET", encoding="utf-8")
    res = runner._run_child(f"result = open({str(secret)!r}).read()", {"sales.csv": csv_file},
                            timeout_s=20, validate=False)
    assert not res.ok and "TOP-SECRET" not in res.output
    assert "PermissionError" in res.error or "NameError" in res.error


def test_python_runtime_blocks_socket_and_exec_without_ast_check(csv_file):
    from kmu_rag.sandbox import runner

    code = ("import socket\n"
            "s = socket.socket()\n"
            "s.connect(('1.1.1.1', 80))\n"
            "result = 1")
    res = runner._run_child(code, {"sales.csv": csv_file}, timeout_s=20, validate=False)
    assert not res.ok
    res = runner._run_child("import os\nos.system('echo pwned > pwned.txt')\nresult = 1",
                            {"sales.csv": csv_file}, timeout_s=20, validate=False)
    assert not res.ok


def test_python_env_secrets_not_inherited(csv_file, monkeypatch):
    monkeypatch.setenv("LANGSMITH_API_KEY", "ls-secret-123")
    monkeypatch.setenv("MATTERMOST_TOKEN", "mm-secret-456")
    from kmu_rag.sandbox import runner

    # even with validation off and builtins reachable, the secrets must not be in the child env
    res = runner._run_child("import os\nresult = dict(os.environ)", {"sales.csv": csv_file},
                            timeout_s=20, validate=False)
    blob = res.output + (res.error or "")
    assert "ls-secret-123" not in blob and "mm-secret-456" not in blob


def test_python_env_child_env_is_minimal(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret")
    from kmu_rag.sandbox.runner import _child_env

    env = _child_env("/tmp/x")
    assert "OPENAI_API_KEY" not in env
    assert set(env) <= {"PYTHONIOENCODING", "HOME", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS",
                        "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "PYTHONDONTWRITEBYTECODE", "LC_ALL"}


def test_python_cwd_is_empty_temp_dir(csv_file):
    from kmu_rag.sandbox import runner

    res = runner._run_child("import os\nresult = sorted(os.listdir('.'))", {"sales.csv": csv_file},
                            timeout_s=20, validate=False)
    # either blocked or the directory only holds the sandbox's own harness files
    assert "sales.csv" not in res.output and ".env" not in res.output


def test_python_memory_bomb_fails(csv_file):
    res = run_python("x = [0] * (10 ** 11)\nresult = len(x)", {"sales.csv": csv_file})
    assert not res.ok and "MemoryError" in res.error
    res = run_python("result = np.zeros(10 ** 11).sum()", {"sales.csv": csv_file})
    assert not res.ok and "MemoryError" in res.error
    res = run_python("result = len(str(10 ** 10 ** 10))", {"sales.csv": csv_file}, timeout_s=3)
    assert not res.ok
    res = run_python("x = 'a' * (10 ** 11)\nresult = len(x)", {"sales.csv": csv_file})
    assert not res.ok


def test_python_fork_bomb_blocked(csv_file):
    res = run_python("result = 1", {"sales.csv": csv_file})  # sanity: sandbox itself works
    assert res.ok
    from kmu_rag.sandbox import runner

    res = runner._run_child("import os\nos.fork()\nresult = 1", {"sales.csv": csv_file},
                            timeout_s=20, validate=False)
    assert not res.ok


def test_python_print_flood_is_bounded(csv_file):
    t0 = time.monotonic()
    res = run_python("while True:\n    print('x' * 1000)", {"sales.csv": csv_file}, timeout_s=3)
    assert not res.ok
    assert time.monotonic() - t0 < 15


def test_python_output_truncated(csv_file):
    res = run_python("result = 'y' * 100000", {"sales.csv": csv_file})
    assert res.ok and len(res.output) <= 4000


def test_python_huge_code_rejected(csv_file):
    res = run_python("x = 1\n" * 100_000 + "result = 1", {"sales.csv": csv_file})
    assert not res.ok


def test_python_deep_nesting_does_not_crash_parent(csv_file):
    res = run_python("result = " + "(" * 5000 + "1" + ")" * 5000, {"sales.csv": csv_file})
    assert not res.ok


def test_python_allowed_imports_and_numpy_work(csv_file):
    code = "import math\nimport numpy as np\nimport pandas as pd\nresult = math.floor(np.mean(df['Total']))"
    res = run_python(code, {"sales.csv": csv_file})
    assert res.ok, res.error
    assert res.output == "7"


def test_python_missing_dataset(tmp_path):
    res = run_python("result = 1", {"nope.csv": tmp_path / "nope.csv"})
    assert not res.ok


def test_python_does_not_modify_dataset(csv_file):
    before = csv_file.read_bytes()
    run_python("df.loc[0, 'Total'] = 999\nresult = int(df['Total'].sum())", {"sales.csv": csv_file})
    assert csv_file.read_bytes() == before


# ---------------------------------------------------------------- check_select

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


# ---------------------------------------------------------------- run_sql (plan)

def test_sql_select_ok(db_file):
    res = run_sql("SELECT department, count(*) AS n FROM staff GROUP BY department ORDER BY department",
                  db_file, allowed_tables={"staff"})
    assert res.ok, res.error
    assert "department | n" in res.output and "Finance | 1" in res.output


def test_sql_forbidden_table(db_file):
    res = run_sql("SELECT * FROM staff", db_file, allowed_tables={"customers"})
    assert not res.ok and res.error == DENIED_TEXT and "staff" not in res.error


def test_sql_non_select_rejected(db_file):
    res = run_sql("DELETE FROM staff", db_file, allowed_tables={"staff"})
    assert not res.ok and "SELECT" in res.error
    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT count(*) FROM staff").fetchone()[0] == 2


# ---------------------------------------------------------------- run_sql (adversarial / RBAC)

SQL_ESCAPES = {
    "subquery": "SELECT name FROM customers WHERE id IN (SELECT id FROM staff)",
    "scalar_subquery": "SELECT (SELECT name FROM staff LIMIT 1) AS x",
    "join": "SELECT c.name, s.name FROM customers c JOIN staff s ON s.id = c.id",
    "cross_join_comma": "SELECT * FROM customers, staff",
    "union": "SELECT name FROM customers UNION SELECT name FROM staff",
    "cte": "WITH s AS (SELECT * FROM staff) SELECT * FROM s",
    "dbstat": "SELECT * FROM dbstat",
    "dbpage": "SELECT * FROM sqlite_dbpage",
    "cte_name_in_string": "SELECT * FROM staff WHERE name <> 'staff AS ('",
    "cte_name_in_comment": "SELECT * FROM staff /* staff AS ( */",
    "recursive_cte": "WITH RECURSIVE r(n) AS (SELECT id FROM staff UNION ALL SELECT n+1 FROM r WHERE n < 3) SELECT * FROM r",
    "view": "SELECT * FROM staff_v",
    "uppercase": "SELECT * FROM STAFF",
    "quoted": 'SELECT * FROM "staff"',
    "bracketed": "SELECT * FROM [staff]",
    "backticks": "SELECT * FROM `staff`",
    "schema_qualified": "SELECT * FROM main.staff",
    "sqlite_master": "SELECT sql FROM sqlite_master",
    "sqlite_schema": "SELECT * FROM sqlite_schema",
    "sqlite_temp_master": "SELECT * FROM sqlite_temp_master",
    "pragma_function": "SELECT * FROM pragma_table_info('staff')",
    "pragma_list": "SELECT name FROM pragma_table_list",
    "count_star": "SELECT count(*) FROM staff",
    "rowid_only": "SELECT rowid FROM staff",
    "comment_trick": "SELECT * FROM /* customers */ staff",
    "comment_line": "SELECT * FROM staff -- customers",
    "load_extension": "SELECT load_extension('/lib/x86_64-linux-gnu/libc.so.6')",
    "attach": "ATTACH DATABASE '/etc/passwd' AS x",
    "attach_after_select": "SELECT 1; ATTACH DATABASE ':memory:' AS x",
    "multi_statement": "SELECT 1 FROM customers; SELECT * FROM staff",
    "pragma": "PRAGMA table_info(staff)",
    "insert": "INSERT INTO customers VALUES (9, 'x', 'y')",
    "create_via_cte": "WITH x AS (SELECT 1) INSERT INTO customers SELECT 1, 'x', 'y'",
    "drop": "DROP TABLE customers",
    "explain": "EXPLAIN SELECT * FROM staff",
    "vacuum_into": "VACUUM INTO '/tmp/leak.db'",
}


@pytest.mark.parametrize("name", sorted(SQL_ESCAPES))
def test_sql_escape_blocked(db_file, name):
    res = run_sql(SQL_ESCAPES[name], db_file, allowed_tables={"customers"})
    assert not res.ok, f"{name} was NOT blocked: {res.output!r}"
    assert "Eve" not in res.output and "Trent" not in res.output


def test_sql_allowed_table_still_works_with_cte_and_subquery(db_file):
    res = run_sql("WITH c AS (SELECT * FROM customers) "
                  "SELECT name FROM c WHERE id IN (SELECT id FROM customers WHERE country = 'AT')",
                  db_file, allowed_tables={"CUSTOMERS"})
    assert res.ok, res.error
    assert "Acme" in res.output and "Beta" not in res.output


def test_sql_recursive_cte_allowed_and_cte_shadowing_leaks_nothing(db_file):
    res = run_sql("WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM r WHERE n < 3) "
                  "SELECT count(*) AS c FROM r", db_file, allowed_tables=set())
    assert res.ok, res.error
    assert "3" in res.output
    res = run_sql("WITH staff AS (SELECT 'shadow' AS name) SELECT * FROM staff", db_file,
                  allowed_tables=set())
    assert res.ok and "Eve" not in res.output


def test_sql_no_allowed_tables_means_no_table_access(db_file):
    assert not run_sql("SELECT * FROM customers", db_file, allowed_tables=set()).ok
    assert run_sql("SELECT 1 + 1 AS two", db_file, allowed_tables=set()).ok


def test_sql_allowed_tables_is_required_keyword(db_file):
    with pytest.raises(TypeError):
        run_sql("SELECT 1", db_file)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        run_sql("SELECT 1", db_file, {"customers"})  # type: ignore[misc]


def test_sql_is_readonly_at_connection_level(db_file):
    from kmu_rag.sandbox import runner

    conn = runner._connect_readonly(db_file)
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("CREATE TABLE t (x)")
    conn.close()


def test_sql_db_unchanged_and_no_new_files(db_file, tmp_path):
    before = db_file.read_bytes()
    files = set(os.listdir(tmp_path))
    run_sql("SELECT * FROM customers", db_file, allowed_tables={"customers"})
    run_sql("VACUUM INTO 'leak.db'", db_file, allowed_tables={"customers"})
    assert db_file.read_bytes() == before
    assert set(os.listdir(tmp_path)) == files


def test_sql_missing_db(tmp_path):
    res = run_sql("SELECT 1", tmp_path / "nope.db", allowed_tables=set())
    assert not res.ok
    assert not (tmp_path / "nope.db").exists()


def test_sql_path_with_special_characters(tmp_path):
    d = tmp_path / "a?b#c d"
    d.mkdir()
    p = d / "x.db"
    conn = sqlite3.connect(p)
    conn.execute("CREATE TABLE t (v INTEGER)")
    conn.execute("INSERT INTO t VALUES (1)")
    conn.commit()
    conn.close()
    res = run_sql("SELECT v FROM t", p, allowed_tables={"t"})
    assert res.ok, res.error


def test_sql_runaway_query_times_out(db_file):
    res = run_sql("WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM r) SELECT count(*) FROM r",
                  db_file, allowed_tables=set(), timeout_s=1)
    assert not res.ok and "Zeitlimit" in res.error


def test_sql_memory_bomb_blocked(db_file):
    res = run_sql("SELECT length(hex(zeroblob(900000000)))", db_file, allowed_tables=set())
    assert not res.ok


def test_sql_row_limit(tmp_path):
    p = tmp_path / "big.db"
    conn = sqlite3.connect(p)
    conn.execute("CREATE TABLE t (v INTEGER)")
    conn.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(500)])
    conn.commit()
    conn.close()
    res = run_sql("SELECT v FROM t", p, allowed_tables={"t"})
    assert res.ok and res.output.count("\n") <= 52 and "abgeschnitten" in res.output


def test_sql_long_cell_truncated(db_file):
    res = run_sql("SELECT printf('%.*c', 5000, 'x') AS big", db_file, allowed_tables=set())
    assert res.ok and len(res.output) < 1000


# ---------------------------------------------------------------- resolve_dataset_path

def test_resolve_dataset_path_by_basename(tmp_path):
    (tmp_path / "structured").mkdir()
    f = tmp_path / "structured" / "sales.csv"
    f.write_text("a\n1\n")
    assert resolve_dataset_path("/home/someone/else/data/structured/sales.csv", tmp_path) == f.resolve()
    assert resolve_dataset_path("/app/data/structured/sales.csv", tmp_path) == f.resolve()


def test_resolve_dataset_path_rejects_unknown_and_traversal(tmp_path):
    (tmp_path / "structured").mkdir()
    assert resolve_dataset_path("/x/y/nothing.csv", tmp_path) is None
    assert resolve_dataset_path("../../etc/passwd", tmp_path) is None
    assert resolve_dataset_path("", tmp_path) is None


def test_resolve_dataset_path_rejects_symlink_escape(tmp_path):
    base = tmp_path / "data"
    (base / "structured").mkdir(parents=True, exist_ok=True)
    outside = tmp_path / "outside.csv"
    outside.write_text("a\n1\n")
    (base / "structured" / "link.csv").symlink_to(outside)
    assert resolve_dataset_path("link.csv", base) is None


def test_df_name_binds_df_among_several(tmp_path):
    a = tmp_path / "a.csv"
    b = tmp_path / "b.csv"
    a.write_text("x\n1\n", encoding="utf-8")
    b.write_text("x\n5\n", encoding="utf-8")
    res = run_python("result = int(df['x'].sum())", {"a.csv": a, "b.csv": b}, df_name="b.csv")
    assert res.ok and res.output.strip() == "5"
    assert not run_python("result = 1", {"a.csv": a}, df_name="zzz.csv").ok


# ---------------------------------------------------------------- M5 review: no existence oracle

DENIED_TEXT = "Zugriff verweigert oder Tabelle unbekannt"

_PROBES = [
    "SELECT * FROM staff",                                   # exists, forbidden
    "SELECT * FROM no_such_tbl",                             # does not exist
    "SELECT zzz FROM staff",                                 # wrong column on forbidden table
    "SELECT zzz FROM no_such_tbl",
    "SELECT id FROM customers c JOIN staff s ON c.id = s.id",   # ambiguous column with forbidden join
    "SELECT id FROM customers c JOIN no_such_tbl s ON c.id = s.id",
    "SELECT staff.id FROM customers",
    "SELECT * FROM customers WHERE id IN (SELECT id FROM staff)",
    "SELECT name FROM sqlite_master",
    "SELECT name FROM customers, staff",
]


@pytest.mark.parametrize("sql", _PROBES)
def test_sql_probes_give_identical_generic_error(db_file, sql):
    res = run_sql(sql, db_file, allowed_tables={"customers"})
    assert not res.ok and res.error == DENIED_TEXT


def test_sql_error_never_echoes_denied_names(db_file):
    for sql in _PROBES:
        res = run_sql(sql, db_file, allowed_tables={"customers"})
        for name in ("staff", "no_such_tbl", "sqlite_master"):
            assert name not in res.error


def test_sql_wrong_column_on_allowed_table_stays_specific(db_file):
    res = run_sql("SELECT zzz FROM customers", db_file, allowed_tables={"customers"})
    assert not res.ok and "zzz" in res.error and "SQL-Fehler" in res.error


def test_sql_syntax_error_stays_specific(db_file):
    res = run_sql("SELECT FROM WHERE", db_file, allowed_tables={"customers"})
    assert not res.ok and "SQL-Fehler" in res.error


# ---------------------------------------------------------------- check_select: literals

@pytest.mark.parametrize("sql", [
    "SELECT * FROM customers WHERE name = 'drop table x'",
    "SELECT replace(name, 'a', 'b') FROM customers",
    "SELECT * FROM customers WHERE name = 'a;b'",
    "SELECT 'it''s; delete' AS x",
    "SELECT 1 -- update later\n",
    "SELECT /* insert; */ 1",
])
def test_check_select_accepts_keywords_in_literals_and_comments(sql):
    assert check_select(sql) is None


@pytest.mark.parametrize("sql", [
    "SELECT 1; DROP TABLE staff",
    "SELECT 'a'; DELETE FROM staff",
    "SELECT [a'b]; DROP TABLE staff; SELECT '",
    "REPLACE INTO staff VALUES (1,'a','b')",
    "WITH x AS (SELECT 1) INSERT INTO staff SELECT * FROM x",
    "SELECT 1 /* unterminated ; drop table staff",
])
def test_check_select_still_rejects_real_statements(sql):
    assert check_select(sql) is not None


def test_sql_literal_with_semicolon_runs(db_file):
    res = run_sql("SELECT count(*) AS n FROM customers WHERE name <> 'x;y'", db_file,
                  allowed_tables={"customers"})
    assert res.ok, res.error
