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


def test_one_application_shell_with_eleven_switchable_views():
    assert PAGE.count('<section class="view"') == 11
    assert PAGE.count('<aside class="side">') == 1 and PAGE.count('<div class="top">') == 1
    ids = re.findall(r'<section class="view" data-view="([a-z]+)"', PAGE)
    assert ids == [vid for vid, _ in sc.VIEWS] and len(set(ids)) == 11
    assert ".view{display:none}" in PAGE and "scroll-snap" not in PAGE
    for label in ("Chat", "Wissensbasis", "Pipeline-Vergleich", "Evaluation", "Antwortqualität", "Konversationen",
                  "Zugriff &amp; Rollen", "Architektur"):
        assert f"<span>{label}</span>" in PAGE, label


def test_every_view_is_reachable_from_the_navigation_or_the_switcher():
    nav_targets = set(re.findall(r'class="nav" data-go="([a-z]+)"', PAGE))
    conv_targets = set(re.findall(r'class="conv" data-go="([a-z]+)"', PAGE))
    palette = set(re.findall(r'<li data-go="([a-z]+)">', PAGE))
    assert nav_targets == {"chat", "knowledge", "pipelines", "eval", "quality", "convs", "access", "arch"}
    assert conv_targets == {"chat", "data", "reflector"}
    assert palette == {vid for vid, _ in sc.VIEWS}
    assert PAGE.count('data-go="trace" class="tab') == 2 and PAGE.count('data-go="chat" class="tab') == 2  # tabs in both views
    for vid in palette:
        assert f'data-view="{vid}"' in PAGE


def test_switching_script_is_local_and_keeps_the_address_bar_clean():
    js = sc.JS
    assert "keydown" in js and "ArrowRight" in js and "metaKey" in js and "sessionStorage" in js
    for forbidden in ("fetch(", "XMLHttpRequest", "location.", "history.", "pushState", "replaceState", "window.open", "import("):
        assert forbidden not in js, forbidden
    assert "<script>" in PAGE and not re.search(r"<script[^>]+src=", PAGE)


def test_no_marker_that_reveals_the_purpose_of_the_page():
    text = re.sub(r"<style>.*?</style>", "", PAGE, flags=re.S).lower()
    for word in ("screenshot", "abbildung", "figure", "haltepunkt", "bildunterschrift", "capture", "mock", "demo", "platzhalter"):
        assert word not in text, word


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
    for key in ("incomplete", "hallucination"):  # the two categories that appear in the rated conversations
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
    assert "Ctrl+C stops AND removes the container" in ok.stdout and "--purge" in ok.stdout and "set -u" not in ok.stdout
    bad = run_sh("--bogus")
    assert bad.returncode == 2 and "--help" in bad.stderr
    assert run_sh("--port", "abc", "status").returncode == 2


def test_showcase_script_is_executable_and_bash_clean():
    assert (ROOT / "showcase.sh").stat().st_mode & 0o111
    assert subprocess.run(["bash", "-n", str(ROOT / "showcase.sh")]).returncode == 0
    body = (ROOT / "showcase.sh").read_text()
    assert "busybox:1.37.0" in body and "--read-only" in body and "127.0.0.1" in body
    # one-command workflow: foreground by default, the container deletes itself and is removed on Ctrl+C
    assert "ACTION=run" in body and "docker run -d --rm" in body and "trap " in body and "INT TERM HUP" in body
