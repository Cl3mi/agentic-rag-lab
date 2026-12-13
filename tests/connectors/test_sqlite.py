import sqlite3

from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.sqlite import SqliteConnector
from kmu_rag.settings import get_settings


def test_sqlite_tables_as_items():
    s = get_settings()
    db = s.data_dir / "structured" / "firma.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE staff (id INTEGER PRIMARY KEY, name TEXT, department TEXT)")
    con.executemany("INSERT INTO staff VALUES (?,?,?)", [(i, f"P{i}", "Sales") for i in range(1, 26)])
    con.execute("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT)")
    con.commit()
    con.close()

    conn = SqliteConnector(s.data_dir / "structured", AccessPolicy(rules=[("sql:staff", ["manager"])]))
    items = {i.source_id: i for i in conn.fetch()}
    assert set(items) == {"sql:staff", "sql:customers"}
    staff = items["sql:staff"]
    assert staff.type == "sql" and staff.access_roles == ["manager"]
    assert staff.metadata == {"db_path": str(db), "table": "staff", "columns": ["id", "name", "department"],
                              "n_rows": 25}
    assert "CREATE TABLE staff" in staff.text and "Anzahl Zeilen: 25" in staff.text
    assert "## Zeilen 21–25\nid | name | department\n21 | P21 | Sales" in staff.text
    assert items["sql:customers"].metadata["n_rows"] == 0


def test_sqlite_unreadable_db_keeps_old_chunks():
    s = get_settings()
    (s.data_dir / "structured" / "kaputt.db").write_bytes(b"this is not a sqlite database" * 50)
    conn = SqliteConnector(s.data_dir / "structured", AccessPolicy(rules=[]))
    assert conn.fetch() == []
    # table ids of an unreadable db are unknown, so the whole prefix is reported failed (old chunks kept)
    assert conn.last_ok is False


def test_sqlite_missing_dir_is_not_ok(tmp_path):
    conn = SqliteConnector(tmp_path / "nope", AccessPolicy())
    assert conn.fetch() == [] and conn.last_ok is False


def test_sqlite_empty_dir_is_ok():
    conn = SqliteConnector(get_settings().data_dir / "structured", AccessPolicy())
    assert conn.fetch() == [] and conn.last_ok is True
