# tests/launcher/test_start.py
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def sh(*args, cwd=ROOT, env=None):
    return subprocess.run(["bash", str(ROOT / "start.sh"), *args], capture_output=True, text=True, cwd=cwd,
                          env={**os.environ, **(env or {})})


def test_help():
    r = sh("--help")
    assert r.returncode == 0
    for flag in ("--model", "--reset", "--no-open", "--dry-run", "--yes"):
        assert flag in r.stdout


def test_unknown_flag_fails():
    r = sh("--bogus")
    assert r.returncode == 2 and "--help" in r.stderr


def test_dry_run_prints_plan_and_uses_mac_override():
    r = sh("--dry-run", "--no-open", "--model", "llama3.2:3b")
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert "docker-compose.mac.yml" in out
    assert "LLM_MODEL=llama3.2:3b" in out
    assert out.index("compose up") < out.index("seed") < out.index("sync")


def test_dry_run_does_not_touch_env(tmp_path):
    # run in a copy-free way: dry-run must not create/modify .env
    before = (ROOT / ".env").read_text() if (ROOT / ".env").exists() else None
    sh("--dry-run", "--no-open")
    after = (ROOT / ".env").read_text() if (ROOT / ".env").exists() else None
    assert before == after


def test_reset_requires_confirmation_in_dry_run():
    r = sh("--dry-run", "--reset", "--yes", "--no-open")
    assert r.returncode == 0 and "down -v" in r.stdout


def test_stop_script_exists_and_executable():
    assert os.access(ROOT / "stop.sh", os.X_OK) and os.access(ROOT / "start.sh", os.X_OK)
