# tests/launcher/test_compose.py
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(shutil.which("docker") is None, reason="docker not installed")


def config(*files, env=None):
    cmd = ["docker", "compose"]
    for f in files:
        cmd += ["-f", str(ROOT / f)]
    cmd += ["config", "--format", "json"]
    import os
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, env={**os.environ, **(env or {})})
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_base_keeps_nvidia_reservation():
    cfg = config("docker-compose.yml")
    assert cfg["services"]["ollama"]["deploy"]["resources"]["reservations"]["devices"]


def test_mac_override_drops_gpu_and_pins_mattermost_amd64():
    cfg = config("docker-compose.yml", "docker-compose.mac.yml")
    assert "devices" not in cfg["services"]["ollama"].get("deploy", {}).get("resources", {}).get("reservations", {})
    assert cfg["services"]["mattermost"]["platform"] == "linux/amd64"


def test_ports_are_parameterised():
    cfg = config("docker-compose.yml", "docker-compose.mac.yml",
                 env={"APP_PORT": "18501", "MATTERMOST_PORT": "18065", "SEARXNG_PORT": "18080", "GREENMAIL_SMTP_PORT": "13025", "GREENMAIL_IMAP_PORT": "13143", "PHOENIX_PORT": "16006"})
    published = {s: [p["published"] for p in v.get("ports", [])] for s, v in cfg["services"].items()}
    assert "18501" in published["app"] and "18065" in published["mattermost"]
    assert "13025" in published["greenmail"] and "13143" in published["greenmail"]
    assert "18080" in published["searxng"] and "16006" in published["phoenix"]
    assert cfg["services"]["app"]["environment"]["MATTERMOST_PUBLIC_URL"].endswith(":18065")


def test_mac_override_caps_cpu_and_memory_and_serialises_ollama():
    cfg = config("docker-compose.yml", "docker-compose.mac.yml",
                 env={"OLLAMA_CPUS": "3", "OLLAMA_MEM_LIMIT": "6g", "APP_MEM_LIMIT": "3g"})
    ollama = cfg["services"]["ollama"]
    assert float(ollama["cpus"]) == 3.0 and int(ollama["mem_limit"]) == 6 * 1024**3
    assert ollama["environment"]["OLLAMA_NUM_PARALLEL"] == "1"
    assert ollama["environment"]["OLLAMA_MAX_LOADED_MODELS"] == "1"
    assert int(cfg["services"]["app"]["mem_limit"]) == 3 * 1024**3
    assert cfg["services"]["mattermost"]["mem_limit"]


def test_base_file_has_no_resource_caps():
    cfg = config("docker-compose.yml")
    assert "mem_limit" not in cfg["services"]["ollama"] and "cpus" not in cfg["services"]["ollama"]


def test_mac_override_limits_app_threads_to_cpu_cap():
    cfg = config("docker-compose.yml", "docker-compose.mac.yml", env={"APP_CPUS": "3"})
    env = cfg["services"]["app"]["environment"]
    assert env["OMP_NUM_THREADS"] == "3" and env["MKL_NUM_THREADS"] == "3"
    assert env["OLLAMA_URL"].startswith("http://ollama")  # base environment is merged, not replaced


def test_mac_override_raises_llm_timeout_for_cpu_inference():
    cfg = config("docker-compose.yml", "docker-compose.mac.yml")
    assert cfg["services"]["app"]["environment"]["LLM_TIMEOUT_S"] == "600"


def test_mac_override_never_auto_restarts_services():
    cfg = config("docker-compose.yml", "docker-compose.mac.yml")
    for name, svc in cfg["services"].items():
        assert svc.get("restart", "no") == "no", name
