from kmu_rag.access import AccessPolicy
from kmu_rag.connectors.csv import CsvConnector
from kmu_rag.settings import get_settings


def test_csv_schema_and_row_groups():
    s = get_settings()
    rows = "\n".join(f"{i},Item{i},{i * 2}" for i in range(1, 46))
    (s.data_dir / "structured" / "spend.csv").write_text("ID,Name,Cost\n" + rows + "\n", encoding="utf-8")
    (s.data_dir / "uploads" / "neu.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    conn = CsvConnector(s.data_dir / "structured", s.data_dir / "uploads",
                        AccessPolicy(rules=[("csv:spend.csv", ["manager"])]))
    items = {i.source_id: i for i in conn.fetch()}
    assert set(items) == {"csv:spend.csv", "csv:neu.csv"}
    spend = items["csv:spend.csv"]
    assert spend.type == "csv" and spend.access_roles == ["manager"]
    assert spend.metadata["columns"] == ["ID", "Name", "Cost"] and spend.metadata["n_rows"] == 45
    assert spend.metadata["path"].endswith("spend.csv")
    assert "Spalten: ID, Name, Cost" in spend.text and "Anzahl Zeilen: 45" in spend.text
    assert spend.text.count("## Zeilen ") == 3
    assert "## Zeilen 41–45\nID,Name,Cost\n41,Item41,82" in spend.text
    assert items["csv:neu.csv"].metadata["uploaded"] is True


def test_csv_upload_name_clash_structured_wins(caplog):
    s = get_settings()
    (s.data_dir / "structured" / "spend.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (s.data_dir / "uploads" / "spend.csv").write_text("x,y\n9,9\n", encoding="utf-8")
    conn = CsvConnector(s.data_dir / "structured", s.data_dir / "uploads", AccessPolicy())
    with caplog.at_level("WARNING"):
        items = conn.fetch()
    assert [i.source_id for i in items] == ["csv:spend.csv"]
    assert items[0].metadata["uploaded"] is False and items[0].metadata["columns"] == ["a", "b"]
    assert "same name" in caplog.text


def test_csv_missing_structured_dir_is_not_ok(tmp_path):
    conn = CsvConnector(tmp_path / "nope", tmp_path / "uploads-nope", AccessPolicy())
    assert conn.fetch() == [] and conn.last_ok is False


def test_csv_empty_structured_dir_is_ok():
    s = get_settings()
    conn = CsvConnector(s.data_dir / "structured", s.data_dir / "uploads", AccessPolicy())
    assert conn.fetch() == [] and conn.last_ok is True


def test_csv_rule_beats_upload_override(tmp_path):
    uploads = tmp_path / "up"
    uploads.mkdir()
    (uploads / "payroll1.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    policy = AccessPolicy(rules=[("csv:payroll*", ["manager"])], overrides={"csv:payroll1.csv": ["manager", "user"]})
    items = CsvConnector(tmp_path / "nope", uploads, policy).fetch()
    assert items[0].access_roles == ["manager"]
