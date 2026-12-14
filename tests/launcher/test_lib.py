# tests/launcher/test_lib.py
import os
import stat
import shutil
import subprocess
from pathlib import Path

import pytest

BASH = shutil.which("bash")
LIB = Path(__file__).resolve().parents[2] / "scripts" / "launcher" / "lib.sh"


def stub(bin_dir: Path, name: str, body: str) -> None:
    p = bin_dir / name
    p.write_text("#!/bin/sh\n" + body + "\n")
    p.chmod(p.stat().st_mode | stat.S_IEXEC)


def run(tmp_path, call: str, stubs: dict[str, str] | None = None, env: dict | None = None):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name, body in (stubs or {}).items():
        stub(bin_dir, name, body)
    e = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", **(env or {})}
    return subprocess.run([BASH, "-c", f'source "{LIB}"; {call}'], capture_output=True, text=True, env=e,
                          cwd=tmp_path)


def test_check_docker_missing(tmp_path):
    # PATH reduced to an empty stub dir: docker must not be found, even if installed in /usr/bin
    (tmp_path / "bin").mkdir(exist_ok=True)
    r = run(tmp_path, "check_docker", env={"PATH": str(tmp_path / "bin")})
    assert r.returncode == 1 and "Docker" in r.stderr


def test_check_docker_daemon_down(tmp_path):
    r = run(tmp_path, "check_docker", {"docker": "exit 1"})
    assert r.returncode == 1 and "Docker Desktop" in r.stderr


def test_check_docker_ok(tmp_path):
    r = run(tmp_path, "check_docker", {"docker": 'case "$1" in info) echo ok;; compose) echo "Docker Compose version v2.29.1";; esac'})
    assert r.returncode == 0


def test_check_docker_compose_too_old(tmp_path):
    r = run(tmp_path, "check_docker",
            {"docker": 'case "$1" in info) echo ok;; compose) echo "Docker Compose version v2.20.0";; esac'})
    assert r.returncode == 1 and "2.24" in r.stderr


@pytest.mark.parametrize("bytes_,ok", [(16 * 1024**3, True), (12 * 1024**3, True), (8 * 1024**3, False)])
def test_check_memory(tmp_path, bytes_, ok):
    r = run(tmp_path, "check_memory 12", {"docker": f'echo {bytes_}'})
    assert (r.returncode == 0) is ok
    if not ok:
        assert "Docker Desktop" in r.stderr and "12" in r.stderr


@pytest.mark.parametrize("kb,ok", [(40 * 1024 * 1024, True), (5 * 1024 * 1024, False)])
def test_check_disk(tmp_path, kb, ok):
    r = run(tmp_path, "check_disk 15", {"df": f'echo "Filesystem 1024-blocks Used Available Capacity Mounted"; echo "x 1 1 {kb} 1% /"'})
    assert (r.returncode == 0) is ok


def test_check_ports_busy(tmp_path):
    r = run(tmp_path, "check_ports 8501 8065", {"lsof": 'case "$*" in *8065*) echo "node 1 u 1u IPv4 0 0t0 TCP *:8065 (LISTEN)";; esac'})
    assert r.returncode == 1 and "8065" in r.stderr and "8501" not in r.stderr


def test_check_ports_free(tmp_path):
    assert run(tmp_path, "check_ports 8501", {"lsof": "exit 1"}).returncode == 0


def test_ensure_env_creates_from_example_and_sets_model(tmp_path):
    (tmp_path / "example.env").write_text("A=1\nLLM_MODEL=llama3.2:3b\n")
    r = run(tmp_path, 'ensure_env example.env .env "qwen2.5:7b"')
    assert r.returncode == 0
    assert (tmp_path / ".env").read_text() == "A=1\nLLM_MODEL=qwen2.5:7b\n"


def test_ensure_env_keeps_existing_values_without_model_flag(tmp_path):
    (tmp_path / "example.env").write_text("LLM_MODEL=llama3.2:3b\n")
    (tmp_path / ".env").write_text("LLM_MODEL=mine\nB=2\n")
    run(tmp_path, 'ensure_env example.env .env ""')
    assert (tmp_path / ".env").read_text() == "LLM_MODEL=mine\nB=2\n"


def test_ensure_env_updates_model_when_flag_given_and_appends_if_missing(tmp_path):
    (tmp_path / "example.env").write_text("A=1\n")
    (tmp_path / ".env").write_text("A=1\n")
    run(tmp_path, 'ensure_env example.env .env "llama3.2:3b"')
    assert (tmp_path / ".env").read_text() == "A=1\nLLM_MODEL=llama3.2:3b\n"
    run(tmp_path, 'ensure_env example.env .env "qwen2.5:7b"')
    assert (tmp_path / ".env").read_text() == "A=1\nLLM_MODEL=qwen2.5:7b\n"


def test_wait_for_url_times_out_with_hint(tmp_path):
    r = run(tmp_path, 'wait_for_url "Test" http://127.0.0.1:9 1', {"curl": "exit 7"})
    assert r.returncode == 1 and "Test" in r.stderr


def test_wait_for_url_succeeds(tmp_path):
    r = run(tmp_path, 'wait_for_url "Test" http://x 5', {"curl": "exit 0"})
    assert r.returncode == 0


@pytest.mark.parametrize("ncpu,expected", [("10", "5"), ("8", "4"), ("6", "3"), ("4", "2"), ("2", "2"), ("1", "1"), ("", "2"), ("x", "2")])
def test_default_cpus(tmp_path, ncpu, expected):
    r = run(tmp_path, f'default_cpus "{ncpu}"')
    assert r.stdout.strip() == expected


@pytest.mark.parametrize("model,expected", [("qwen2.5:7b", "8g"), ("llama3.2:3b", "4g"), ("llama3.1:8b", "8g"),
                                             ("qwen2.5:14b", "8g"), ("llama3.3:70b", "40g"), ("phi3", "4g")])
def test_default_ollama_mem(tmp_path, model, expected):
    assert run(tmp_path, f'default_ollama_mem "{model}"').stdout.strip() == expected


NV_OK = {"nvidia-smi": 'case "$1" in -L) echo "GPU 0: NVIDIA GeForce GTX 1660 SUPER (UUID: x)";; --query-gpu=memory.total) echo 6144;; esac'}
DOCKER_NV = {"docker": 'echo \'{"nvidia":{"path":"nvidia-container-runtime"},"runc":{"path":"runc"}}\''}
DOCKER_NO_NV = {"docker": 'echo \'{"runc":{"path":"runc"}}\''}


DOCKER_CDI = {"docker": 'printf "Server:\\n Runtimes: runc io.containerd.runc.v2\\n CDI spec directories:\\n  /etc/cdi\\n  cdi: nvidia.com/gpu=all\\n"'}


def test_detect_gpu_nvidia_via_cdi_device(tmp_path):
    # current nvidia-container-toolkit setups have no "nvidia" runtime, only CDI devices
    assert run(tmp_path, "detect_gpu", {**NV_OK, **DOCKER_CDI}).stdout.strip() == "nvidia"


def test_detect_gpu_nvidia(tmp_path):
    assert run(tmp_path, "detect_gpu", {**NV_OK, **DOCKER_NV}).stdout.strip() == "nvidia"


def test_detect_gpu_cpu_without_nvidia_smi(tmp_path):
    assert run(tmp_path, "detect_gpu", {"nvidia-smi": "exit 9", **DOCKER_NV}).stdout.strip() == "cpu"


def test_detect_gpu_cpu_without_docker_runtime(tmp_path):
    assert run(tmp_path, "detect_gpu", {**NV_OK, **DOCKER_NO_NV}).stdout.strip() == "cpu"


def test_detect_gpu_cpu_when_docker_fails(tmp_path):
    assert run(tmp_path, "detect_gpu", {**NV_OK, "docker": "exit 1"}).stdout.strip() == "cpu"


def test_gpu_vram_mb(tmp_path):
    assert run(tmp_path, "gpu_vram_mb", NV_OK).stdout.strip() == "6144"


def test_gpu_vram_mb_empty_when_unavailable(tmp_path):
    assert run(tmp_path, "gpu_vram_mb", {"nvidia-smi": "exit 9"}).stdout.strip() == ""


def test_gpu_vram_mb_takes_first_gpu_only(tmp_path):
    r = run(tmp_path, "gpu_vram_mb", {"nvidia-smi": 'printf "8192\\n24576\\n"'})
    assert r.stdout.strip() == "8192"


@pytest.mark.parametrize("mode,vram,expected", [
    ("cpu", "", "qwen2.5:7b"), ("cpu", "4000", "qwen2.5:7b"),
    ("nvidia", "8000", "qwen2.5:7b"), ("nvidia", "24576", "qwen2.5:7b"),
    ("nvidia", "6144", "llama3.2:3b"), ("nvidia", "7999", "llama3.2:3b"), ("nvidia", "", "llama3.2:3b")])
def test_default_model_for(tmp_path, mode, vram, expected):
    assert run(tmp_path, f'default_model_for "{mode}" "{vram}"').stdout.strip() == expected
