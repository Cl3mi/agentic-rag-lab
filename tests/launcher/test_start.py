# tests/launcher/test_start.py
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def sh(*args, cwd=ROOT, env=None):
    return subprocess.run(["bash", str(ROOT / "start.sh"), *args], capture_output=True, text=True, cwd=cwd,
                          env={**os.environ, **(env or {})})


def stubbed_path(tmp_path, nvidia=True, runtime=True, vram=6144):
    b = tmp_path / "bin"
    b.mkdir(exist_ok=True)
    smi = b / "nvidia-smi"
    smi.write_text("#!/bin/sh\n" + (f'case "$1" in -L) echo "GPU 0: x";; --query-gpu=memory.total) echo {vram};; esac\n'
                                      if nvidia else "exit 9\n"))
    dk = b / "docker"
    dk.write_text("#!/bin/sh\necho '" + ('{"nvidia":{},"runc":{}}' if runtime else '{"runc":{}}') + "'\n")
    for f in (smi, dk):
        f.chmod(0o755)
    return {"PATH": f"{b}:{os.environ['PATH']}"}


def test_help():
    r = sh("--help")
    assert r.returncode == 0
    for flag in ("--model", "--reset", "--no-open", "--dry-run", "--yes", "--gpu", "--cpu"):
        assert flag in r.stdout


def test_unknown_flag_fails():
    r = sh("--bogus")
    assert r.returncode == 2 and "--help" in r.stderr


def test_dry_run_prints_plan_and_uses_mac_override():
    r = sh("--dry-run", "--no-open", "--cpu", "--model", "llama3.2:3b")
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


def test_cpu_flag_dry_run(tmp_path):
    r = sh("--dry-run", "--no-open", "--cpu", env=stubbed_path(tmp_path))
    assert r.returncode == 0, r.stderr
    assert "Modus: CPU" in r.stdout
    assert "docker-compose.limits.yml" in r.stdout and "docker-compose.mac.yml" in r.stdout
    assert " CPU /" in r.stdout  # Ollama CPU cap applies in CPU mode


def test_gpu_flag_dry_run(tmp_path):
    r = sh("--dry-run", "--no-open", "--gpu", env=stubbed_path(tmp_path, vram=6144))
    assert r.returncode == 0, r.stderr
    assert "Modus: GPU (NVIDIA, 6144 MB)" in r.stdout
    assert "docker-compose.limits.yml" in r.stdout and "docker-compose.mac.yml" not in r.stdout
    assert "CPU /" not in r.stdout  # no Ollama CPU cap on the GPU


def test_gpu_and_cpu_are_mutually_exclusive():
    r = sh("--gpu", "--cpu", "--dry-run")
    assert r.returncode == 2 and "--gpu" in r.stderr and "--cpu" in r.stderr


def test_gpu_flag_fails_fast_without_nvidia(tmp_path):
    r = sh("--dry-run", "--gpu", env=stubbed_path(tmp_path, nvidia=False))
    assert r.returncode != 0 and "NVIDIA" in r.stderr and "--cpu" in r.stderr


def test_gpu_flag_fails_fast_without_docker_runtime(tmp_path):
    r = sh("--dry-run", "--gpu", env=stubbed_path(tmp_path, runtime=False))
    assert r.returncode != 0 and "nvidia-container-toolkit" in r.stderr


def test_auto_detects_gpu(tmp_path):
    r = sh("--dry-run", "--no-open", env=stubbed_path(tmp_path, vram=24576))
    assert "Modus: GPU (NVIDIA, 24576 MB)" in r.stdout
    assert "docker-compose.mac.yml" not in r.stdout


def test_auto_falls_back_to_cpu(tmp_path):
    r = sh("--dry-run", "--no-open", env=stubbed_path(tmp_path, nvidia=False))
    assert "Modus: CPU" in r.stdout and "docker-compose.mac.yml" in r.stdout


def _model_line(out):
    return [ln for ln in out.splitlines() if "LLM_MODEL=" in ln][0]


def _isolated_root(tmp_path, env_text=None):
    """Copy of the launcher without the developer's real .env, so default-model logic is deterministic."""
    import shutil
    d = tmp_path / "repo"
    (d / "scripts" / "launcher").mkdir(parents=True)
    shutil.copy(ROOT / "start.sh", d / "start.sh")
    shutil.copy(ROOT / "scripts/launcher/lib.sh", d / "scripts/launcher/lib.sh")
    shutil.copy(ROOT / "example.env", d / "example.env")
    if env_text is not None:
        (d / ".env").write_text(env_text)
    return d


def run_in(d, *args, env=None):
    return subprocess.run(["bash", str(d / "start.sh"), *args], capture_output=True, text=True, cwd=d,
                          env={**os.environ, **(env or {})})


def test_default_model_small_gpu_is_3b(tmp_path):
    d = _isolated_root(tmp_path)
    r = run_in(d, "--dry-run", "--no-open", env=stubbed_path(tmp_path, vram=6144))
    assert "LLM_MODEL=llama3.2:3b" in _model_line(r.stdout)


def test_default_model_big_gpu_is_7b(tmp_path):
    d = _isolated_root(tmp_path)
    r = run_in(d, "--dry-run", "--no-open", env=stubbed_path(tmp_path, vram=12000))
    assert "LLM_MODEL=qwen2.5:7b" in _model_line(r.stdout)


def test_default_model_cpu_is_7b(tmp_path):
    d = _isolated_root(tmp_path)
    r = run_in(d, "--dry-run", "--no-open", "--cpu", env=stubbed_path(tmp_path))
    assert "LLM_MODEL=qwen2.5:7b" in _model_line(r.stdout)


def test_existing_env_model_wins_over_default(tmp_path):
    d = _isolated_root(tmp_path, "LLM_MODEL=mine:1b\n")
    r = run_in(d, "--dry-run", "--no-open", env=stubbed_path(tmp_path, vram=6144))
    assert "LLM_MODEL=mine:1b" in _model_line(r.stdout)


def test_model_flag_wins_over_default(tmp_path):
    d = _isolated_root(tmp_path, "LLM_MODEL=mine:1b\n")
    r = run_in(d, "--dry-run", "--no-open", "--model", "x:2b", env=stubbed_path(tmp_path, vram=6144))
    assert "LLM_MODEL=x:2b" in _model_line(r.stdout)


def test_stop_script_uses_base_file_only():
    text = (ROOT / "stop.sh").read_text()
    assert "docker-compose.yml" in text and "mac.yml" not in text and "limits.yml" not in text
