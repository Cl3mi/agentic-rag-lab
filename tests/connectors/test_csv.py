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
