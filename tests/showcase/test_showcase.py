"""The static application page: eleven full-viewport screens in one app shell, no markers, fully self-contained."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "showcase"))
import build as sc  # noqa: E402

PAGE = sc.build()


def test_eleven_screens_each_with_sidebar_and_topbar():
    assert PAGE.count('<section class="stage">') == 11
    assert PAGE.count('<aside class="side">') == 11 and PAGE.count('<div class="top">') == 11
    assert re.search(r"\.stage\{height:100vh;scroll-snap-align:start", PAGE)
    assert "scroll-snap-type:y mandatory" in PAGE
    for label in ("Chat", "Wissensbasis", "Pipeline-Vergleich", "Evaluation", "Antwortqualität", "Konversationen",
                  "Zugriff &amp; Rollen", "Architektur"):
        assert f"<span>{label}</span>" in PAGE, label


def test_each_nav_entry_is_active_on_its_own_screen():
    assert PAGE.count('class="nav on"') == 11
    for label, expected in (("Chat", 4), ("Pipeline-Vergleich", 1), ("Konversationen", 1), ("Zugriff &amp; Rollen", 1)):
        assert len(re.findall(rf'class="nav on"><svg[^>]*>(?:(?!</svg>).)*</svg><span>{re.escape(label)}</span>', PAGE)) == expected, label


def test_no_marker_that_reveals_the_purpose_of_the_page():
    text = re.sub(r"<style>.*?</style>", "", PAGE, flags=re.S).lower()
    for word in ("screenshot", "abbildung", "figure", "haltepunkt", "bildunterschrift", "capture", "mock", "demo", "platzhalter"):
        assert word not in text, word
    assert "<script" not in PAGE.lower()


def test_fully_self_contained():
    assert not re.search(r"""(src|href)=["']https?://""", PAGE)
    assert "url(http" not in PAGE and "@import" not in PAGE
    assert PAGE.count("data:font/woff2;base64,") == 4
    assert len(PAGE) < 500_000


def test_figures_come_from_the_repository_results():
    s = sc.load_summary()
    assert sc.pct(s[("S0", "correct_rate")]) in PAGE and sc.pct(s[("S2", "correct_rate")]) in PAGE
    assert sc.pct(s[("R4", "correct_rate")]) in PAGE
    top, second, third = sc.retail_totals()[:3]
    for name, value in (top, second, third):
        assert name in PAGE and sc.de_int(value) in PAGE
    assert top[0] == "Electronics" and sc.de_int(top[1]) == "156.905"


def test_webrag_snapshot_drives_the_chunking_comparison():
    w = sc.load_webrag()
    assert set(w["pipelines"]) == {"chunk", "fact", "llm"} and len(w["queries"]) == w["corpus"]["queries_per_pipeline"]
    for k, p in w["pipelines"].items():
        assert sc.de_int(p["index"]) in PAGE and sc.de_num(p["mrr"], 3) in PAGE
    assert "Chunk-Pipeline" in PAGE and "Fact-Pipeline" in PAGE and "LLM-Pipeline" in PAGE
    assert "Aufschlüsselung je Testfrage" in PAGE and "Recall@10" in PAGE
    # the best value per metric is marked, ties are not
    assert PAGE.count("★") >= 8


def test_feedback_grading_for_finetuning_is_shown():
    w = sc.load_webrag()["feedback_weights"]
    for label in ("Halluzination", "Unvollständige Antwort", "Irrelevanter Kontext", "Irreführend", "Sonstiges"):
        assert label in PAGE
    assert "Trainingsgewicht" in PAGE and "Bereich 0,3 – 2,0" in PAGE
    for key in ("incomplete", "hallucination", "irrelevant", "other"):
        assert sc.de_num(w[key]) in PAGE
    assert w["clip"] == [0.3, 2.0] and w["hallucination"] == 1.8
    assert "Präferenz-Datensatz" in PAGE and "Trainingsdaten (SFT)" in PAGE


def test_access_screen_replaces_the_side_by_side_comparison():
    assert "Dieselbe Frage" not in PAGE
    assert "Letzte Zugriffsentscheidungen" in PAGE and "file:Report_25.pdf" in PAGE and "🔒 nur Manager" in PAGE


def test_snapshot_file_is_valid_json_with_provenance():
    data = json.loads((ROOT / "showcase" / "data" / "webrag_results.json").read_text(encoding="utf-8"))
    assert "Snapshot" in data["_source"]


def test_committed_page_is_up_to_date():
    committed = (ROOT / "showcase" / "dist" / "index.html").read_text(encoding="utf-8")
    assert committed == PAGE, "run: python3 showcase/build.py"


def test_dynamic_text_is_escaped():
    assert sc.esc('<script>alert("x")</script>') == "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;"


def run_sh(*args):
    return subprocess.run(["bash", str(ROOT / "showcase.sh"), *args], capture_output=True, text=True)


def test_showcase_script_help_and_bad_flag():
    ok = run_sh("--help")
    assert ok.returncode == 0 and "--port" in ok.stdout and "8088" in ok.stdout
    bad = run_sh("--bogus")
    assert bad.returncode == 2 and "--help" in bad.stderr
    assert run_sh("--port", "abc", "status").returncode == 2


def test_showcase_script_is_executable_and_bash_clean():
    assert (ROOT / "showcase.sh").stat().st_mode & 0o111
    assert subprocess.run(["bash", "-n", str(ROOT / "showcase.sh")]).returncode == 0
    body = (ROOT / "showcase.sh").read_text()
    assert "busybox:1.37.0" in body and "--read-only" in body and "127.0.0.1" in body
