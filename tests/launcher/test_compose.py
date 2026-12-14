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
