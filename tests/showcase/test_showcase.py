"""The static page for report screenshots: seven isolated components, no markers, fully self-contained."""
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "showcase"))
import build as sc  # noqa: E402

PAGE = sc.build()


def test_seven_components_each_in_its_own_tall_stage():
    assert PAGE.count('<section class="stage">') == 7 and PAGE.count('class="comp"') == 7
    assert re.search(r"\.stage\{min-height:1[5-9]\dvh", PAGE), "stages must be well over one viewport tall"
    assert "scroll-snap-align:center" in PAGE


def test_no_marker_that_reveals_the_purpose_of_the_page():
    text = re.sub(r"<style>.*?</style>", "", PAGE, flags=re.S).lower()
    for word in ("screenshot", "abbildung", "figure", "haltepunkt", "bildunterschrift", "capture", "mock", "demo", "platzhalter"):
        assert word not in text, word
    assert "<script" not in PAGE.lower() and "<nav" not in PAGE.lower()


def test_fully_self_contained():
    assert not re.search(r"""(src|href)=["']https?://""", PAGE)
    assert "url(http" not in PAGE and "@import" not in PAGE
    assert PAGE.count("data:font/woff2;base64,") == 4
    assert len(PAGE) < 400_000


def test_figures_come_from_the_repository_results():
    s = sc.load_summary()
    assert sc.pct(s[("S0", "correct_rate")]) in PAGE and sc.pct(s[("S2", "correct_rate")]) in PAGE
    assert sc.pct(s[("R4", "correct_rate")]) in PAGE
    top, second, third = sc.retail_totals()[:3]
    for name, value in (top, second, third):
        assert name in PAGE and sc.de_int(value) in PAGE
    assert top[0] == "Electronics" and sc.de_int(top[1]) == "156.905"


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
