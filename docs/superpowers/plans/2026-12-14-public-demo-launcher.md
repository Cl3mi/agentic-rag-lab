# Public Demo Launcher Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A colleague clones the repo on a MacBook M4 (Docker Desktop), runs `./start.sh`, and gets the whole stack with seeded data, a CPU Ollama in Docker with `qwen2.5:7b`, and a Streamlit UI that visualises which agent and data source answered.

**Architecture:** A bash 3.2-compatible launcher (`start.sh` + `scripts/launcher/lib.sh`) runs preflight checks, creates `.env`, starts compose with a Mac override file, seeds idempotently, triggers the index sync and opens the browser. The UI gains pure view-model functions (`ui/flow.py`) that turn the existing `AnswerResult.steps/sources` into a graphviz agent-flow diagram, source badges, a timeline and a technical-facts panel, plus a demo sidebar and an architecture page. No new services.

**Tech Stack:** bash (macOS 3.2), Docker Compose >= 2.24 (`!reset`), Python 3.11, Streamlit 1.68 (`st.graphviz_chart`, `:color-badge[]` markdown), pytest, Playwright (existing `scripts/verify_ui.py`).

**Spec:** `docs/superpowers/specs/2026-12-14-public-demo-launcher-design.md`
**Repo / branch:** `/home/clemi/mci/mci-rag-fork`, create `feat/public-demo-launcher` from `feat/endbericht-final-system` (`git switch -c feat/public-demo-launcher`).
**Test command:** `LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false PYTHONPATH=app:. uv run pytest -q`
**Commit trailer (every commit):** `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`
**Guardrails:** never touch `rag-lab-*` containers, never stop/delete `ollama-dev`, never commit `.env`/`var/`/`models/`, do not modify the user's `.env`, no push without the user's approval, ask before large unplanned downloads.

## Deviations from the spec (found while reading the code)

1. **Default preset is unchanged (`S2`).** `get_preset()` already falls back from `finetuned` to `base` embeddings for agent presets (S1/S2) when `models/e5-electric-ft` is missing and records `fallback_from="finetuned"`. So a fresh clone runs S2 on base e5 without any change. Only the expert-mode preset list is filtered (Task 7), and the UI shows a caption when `fallback_from` is set.
2. **Retrieval scores:** the trace only carries one `Source.score` per source (fused/rerank), not separate dense/BM25 values. The technical panel shows that score, not three.

## File structure

| File | Responsibility |
|---|---|
| `scripts/launcher/lib.sh` (create) | Pure bash functions: preflight checks, `.env` handling, wait helpers. Sourced by `start.sh` and tests. |
| `start.sh`, `stop.sh` (create) | Entry points; orchestration only. |
| `docker-compose.mac.yml` (create) | Override: drop NVIDIA reservation, pin Mattermost to amd64, longer health windows. |
| `docker-compose.yml` (modify) | Parameterise remaining host ports via env (`APP_PORT`, `MATTERMOST_PORT`, `SEARXNG_PORT`, `PHOENIX_PORT`). |
| `app/kmu_rag/ui/flow.py` (create) | Pure view-models: flow graph (DOT), badges, timeline, tech facts. No Streamlit import. |
| `app/kmu_rag/ui/flow_view.py` (create) | Streamlit rendering of the view-models. |
| `app/kmu_rag/ui/demo.py` (create) | Demo question catalogue + sidebar. |
| `app/kmu_rag/ui/views/architecture.py` (create) | Static architecture page. |
| `app/kmu_rag/ui/components.py`, `views/chat.py`, `streamlit_app.py`, `ui/state.py` (modify) | Wire the new pieces in. |
| `README.md`, `LICENSE`, `.gitignore` (replace/create/modify) | Public docs, MIT license. |
| `scripts/check_publishable.py` (create) | Secret/personal-data scan over tracked files and history. |
| `tests/launcher/`, `tests/ui/test_flow.py`, `tests/ui/test_demo.py`, `tests/scripts/test_check_publishable.py` (create) | Tests. |

---

### Task 1: Launcher library (preflight, .env, waits)

**Files:**
- Create: `scripts/launcher/lib.sh`
- Create: `tests/launcher/__init__.py`, `tests/launcher/test_lib.py`

All functions print a one-line German-or-English message to stderr and `return 1` on failure; they never call `exit` (so tests can source them). Stubs: tests prepend a temp dir with fake `docker`, `df`, `lsof` to `PATH`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/launcher/test_lib.py
import os
import stat
import subprocess
from pathlib import Path

import pytest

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
    return subprocess.run(["bash", "-c", f'source "{LIB}"; {call}'], capture_output=True, text=True, env=e,
                          cwd=tmp_path)


def test_check_docker_missing(tmp_path):
    # PATH reduced to the stub dir + /usr/bin:/bin without docker
    r = run(tmp_path, "check_docker", env={"PATH": f"{tmp_path/'bin'}:/usr/bin:/bin"})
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
```

- [ ] **Step 2: Run tests, verify they fail**

Run: `PYTHONPATH=app:. uv run pytest tests/launcher -q`
Expected: FAIL (`lib.sh` missing).

- [ ] **Step 3: Implement `scripts/launcher/lib.sh`**

```bash
#!/usr/bin/env bash
# Helpers for start.sh. Bash 3.2 compatible (macOS default). Functions print to stderr and
# return non-zero on failure; they never call `exit`.

err() { printf '%s\n' "$*" >&2; }

check_docker() {
  if ! command -v docker >/dev/null 2>&1; then
    err "Docker wurde nicht gefunden / Docker not found. Install Docker Desktop: https://www.docker.com/products/docker-desktop/"
    return 1
  fi
  if ! docker info >/dev/null 2>&1; then
    err "Der Docker-Daemon antwortet nicht. Bitte Docker Desktop starten und warten, bis es 'running' zeigt, dann ./start.sh erneut ausfuehren."
    return 1
  fi
  local v major minor
  v=$(docker compose version 2>/dev/null | sed -n 's/.*v\{0,1\}\([0-9][0-9]*\.[0-9][0-9]*\)\..*/\1/p' | head -n1)
  major=${v%%.*}; minor=${v##*.}
  if [ -z "$v" ] || [ "$major" -lt 2 ] || { [ "$major" -eq 2 ] && [ "$minor" -lt 24 ]; }; then
    err "Docker Compose >= 2.24 wird benoetigt (gefunden: ${v:-keine}). Bitte Docker Desktop aktualisieren."
    return 1
  fi
}

# check_memory <min_gb>: memory available to the Docker VM
check_memory() {
  local min_gb=$1 bytes gb
  bytes=$(docker info --format '{{.MemTotal}}' 2>/dev/null)
  case "$bytes" in ''|*[!0-9]*) err "Docker-Speicher konnte nicht ermittelt werden."; return 1;; esac
  gb=$((bytes / 1024 / 1024 / 1024))
  if [ "$gb" -lt "$min_gb" ]; then
    err "Docker hat nur ${gb} GB RAM, benoetigt werden mindestens ${min_gb} GB. Docker Desktop > Settings > Resources > Memory auf ${min_gb}+ GB stellen (Apply & restart)."
    return 1
  fi
}

# check_disk <min_gb>: free space in the current directory
check_disk() {
  local min_gb=$1 kb gb
  kb=$(df -Pk . | awk 'NR==2 {print $4}')
  case "$kb" in ''|*[!0-9]*) err "Freier Speicher konnte nicht ermittelt werden."; return 1;; esac
  gb=$((kb / 1024 / 1024))
  if [ "$gb" -lt "$min_gb" ]; then
    err "Nur ${gb} GB frei, benoetigt werden ca. ${min_gb} GB (Images, Modelle, Indizes). Bitte Speicher freigeben."
    return 1
  fi
}

# check_ports <port>...: fail if something already listens on loopback/any
check_ports() {
  local p busy=0
  for p in "$@"; do
    if lsof -nP -iTCP:"$p" -sTCP:LISTEN >/dev/null 2>&1 && [ -n "$(lsof -nP -iTCP:"$p" -sTCP:LISTEN 2>/dev/null)" ]; then
      err "Port ${p} ist bereits belegt. Das belegende Programm beenden oder den Port per Umgebungsvariable aendern (siehe README)."
      busy=1
    fi
  done
  return $busy
}

# ensure_env <example> <target> <model-or-empty>
# Creates <target> from <example> if missing (never overwrites). A non-empty model sets/updates LLM_MODEL.
ensure_env() {
  local example=$1 target=$2 model=$3 tmp
  if [ ! -f "$target" ]; then
    cp "$example" "$target" || return 1
    [ -z "$model" ] && model=${DEFAULT_MODEL:-qwen2.5:7b}
  fi
  [ -z "$model" ] && return 0
  tmp=$(mktemp "${target}.XXXXXX") || return 1
  if grep -q '^LLM_MODEL=' "$target"; then
    sed "s|^LLM_MODEL=.*|LLM_MODEL=${model}|" "$target" > "$tmp"
  else
    cp "$target" "$tmp"
    printf 'LLM_MODEL=%s\n' "$model" >> "$tmp"
  fi
  mv "$tmp" "$target"
}

# wait_for_url <label> <url> <timeout_s>
wait_for_url() {
  local label=$1 url=$2 timeout=$3 waited=0
  while ! curl -fsS -o /dev/null --max-time 5 "$url" 2>/dev/null; do
    if [ "$waited" -ge "$timeout" ]; then
      err "Zeitueberschreitung beim Warten auf ${label} (${url}). Logs: docker compose logs --tail=50"
      return 1
    fi
    sleep 2; waited=$((waited + 2))
    printf '  ... warte auf %s (%ss)\r' "$label" "$waited" >&2
  done
  printf '\n' >&2
}
```

Note for the implementer: the `wait_for_url` test with `timeout=1` must finish quickly: the first `curl` stub fails, `waited=0 < 1` so it sleeps 2s, then `waited=2 >= 1` fails. Acceptable (about 2 s). The `sed` pattern in `check_docker` must handle both `v2.29.1` and `2.29.1`; if a test fails on the regex, fix the regex, not the test.

- [ ] **Step 4: Run tests, verify they pass**

Run: `PYTHONPATH=app:. uv run pytest tests/launcher -q`
Expected: all pass.

- [ ] **Step 5: Check bash 3.2 compatibility**

Run: `bash -n scripts/launcher/lib.sh && grep -nE 'declare -A|\$\{[a-z_]+,,\}|mapfile|readarray|&>>|\[\[ .* =~' scripts/launcher/lib.sh || echo "no bash4-isms"`
Expected: `no bash4-isms`.

- [ ] **Step 6: Commit**

```bash
git switch -c feat/public-demo-launcher
git add scripts/launcher/lib.sh tests/launcher
git commit -m "feat(launcher): preflight and env helpers for start.sh

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Mac compose override and port parameters

**Files:**
- Create: `docker-compose.mac.yml`
- Modify: `docker-compose.yml` (ports of `app`, `mattermost`, `searxng`, `phoenix`; `MATTERMOST_PUBLIC_URL`)
- Create: `tests/launcher/test_compose.py`

- [ ] **Step 1: Read the current port mappings**

Run: `grep -n '"127.0.0.1' docker-compose.yml; grep -n 'MATTERMOST_PUBLIC_URL\|MM_SERVICESETTINGS_SITEURL\|8065' docker-compose.yml`
Note every hard-coded host port (expected: app 8501, mattermost 8065, searxng 8080, phoenix 6006).

- [ ] **Step 2: Write the failing test**

```python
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
                 env={"APP_PORT": "18501", "MATTERMOST_PORT": "18065", "SEARXNG_PORT": "18080", "PHOENIX_PORT": "16006"})
    published = {s: [p["published"] for p in v.get("ports", [])] for s, v in cfg["services"].items()}
    assert "18501" in published["app"] and "18065" in published["mattermost"]
    assert "18080" in published["searxng"] and "16006" in published["phoenix"]
    assert cfg["services"]["app"]["environment"]["MATTERMOST_PUBLIC_URL"].endswith(":18065")
```

- [ ] **Step 3: Run, verify failure**

Run: `PYTHONPATH=app:. uv run pytest tests/launcher/test_compose.py -q`
Expected: FAIL (override missing / ports fixed).

- [ ] **Step 4: Implement**

In `docker-compose.yml` replace each hard-coded host port by `${APP_PORT:-8501}`, `${MATTERMOST_PORT:-8065}`, `${SEARXNG_PORT:-8080}`, `${PHOENIX_PORT:-6006}` (container-side ports unchanged) and set in the `x-app-env` anchor `MATTERMOST_PUBLIC_URL: http://localhost:${MATTERMOST_PORT:-8065}`. If Mattermost's `SiteURL` env uses 8065, parameterise it the same way.

```yaml
# docker-compose.mac.yml - use together with docker-compose.yml (see start.sh).
# Docker Desktop on macOS has no NVIDIA GPU: drop the reservation so Ollama runs on CPU.
services:
  ollama:
    deploy: !reset null
  mattermost:
    # mattermost-preview is amd64-only; Docker Desktop emulates it on Apple silicon (slow first boot).
    platform: linux/amd64
```

If `!reset null` fails on `docker compose config`, use `deploy: !reset {}`.

- [ ] **Step 5: Run tests, verify pass; also confirm the dev stack config is unchanged**

Run: `PYTHONPATH=app:. uv run pytest tests/launcher/test_compose.py -q && docker compose config -q && echo base-ok`
Expected: tests pass, `base-ok`. Do NOT run `docker compose up`.

- [ ] **Step 6: Commit**

```bash
git add docker-compose.yml docker-compose.mac.yml tests/launcher/test_compose.py
git commit -m "feat(launcher): Mac compose override and parameterised host ports

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 3: `start.sh` and `stop.sh`

**Files:**
- Create: `start.sh`, `stop.sh` (mode 755)
- Create: `tests/launcher/test_start.py`

Orchestration order in `start.sh`: parse flags -> preflight -> `ensure_env` -> `compose up -d --build` -> wait for Mattermost ping -> seed (idempotent) -> trigger sync in the `app` container -> wait for app health -> print summary -> open browser. `--dry-run` prints the steps (and the exact compose command) without executing docker, so it is testable.

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run, verify failure**

Run: `PYTHONPATH=app:. uv run pytest tests/launcher/test_start.py -q`
Expected: FAIL (scripts missing).

- [ ] **Step 3: Implement `start.sh`**

```bash
#!/usr/bin/env bash
# One-command launcher: ./start.sh   (see --help). Bash 3.2 compatible.
set -u
ROOT=$(cd "$(dirname "$0")" && pwd)
cd "$ROOT" || exit 1
# shellcheck source=scripts/launcher/lib.sh
. "$ROOT/scripts/launcher/lib.sh"

MODEL=""; RESET=0; NO_OPEN=0; DRY=0; YES=0
APP_PORT=${APP_PORT:-8501}; MATTERMOST_PORT=${MATTERMOST_PORT:-8065}
SEARXNG_PORT=${SEARXNG_PORT:-8080}; PHOENIX_PORT=${PHOENIX_PORT:-6006}
ROUNDCUBE_PORT=${ROUNDCUBE_PORT:-8082}; OLLAMA_PORT=${OLLAMA_PORT:-11435}
export APP_PORT MATTERMOST_PORT SEARXNG_PORT PHOENIX_PORT ROUNDCUBE_PORT OLLAMA_PORT
DEFAULT_MODEL="qwen2.5:7b"; export DEFAULT_MODEL

usage() {
  cat <<'EOF'
Usage: ./start.sh [options]

Starts the complete demo stack (Ollama on CPU in Docker, mail, chat, search, tracing, UI),
seeds the demo data and opens http://localhost:8501.

  --model NAME   chat model to use (default qwen2.5:7b; faster: llama3.2:3b)
  --reset        stop the stack, delete its volumes and var/, start from scratch
  --yes          do not ask for confirmation (with --reset)
  --no-open      do not open the browser
  --dry-run      print the steps without running Docker
  -h, --help     this help

Second and later runs are fast: everything is cached.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --model) [ $# -ge 2 ] || { err "--model braucht einen Wert"; exit 2; }; MODEL=$2; shift 2;;
    --reset) RESET=1; shift;;
    --yes) YES=1; shift;;
    --no-open) NO_OPEN=1; shift;;
    --dry-run) DRY=1; shift;;
    -h|--help) usage; exit 0;;
    *) err "Unbekannte Option: $1 (siehe --help)"; exit 2;;
  esac
done

COMPOSE="docker compose -f docker-compose.yml -f docker-compose.mac.yml"
step() { printf '\n==> %s\n' "$*"; }
run() { if [ "$DRY" -eq 1 ]; then printf '[dry-run] %s\n' "$*"; else "$@"; fi; }

step "1/6 Voraussetzungen pruefen"
if [ "$DRY" -eq 0 ]; then
  check_docker || exit 1
  check_memory 12 || exit 1
  check_disk 15 || exit 1
  if [ -z "$($COMPOSE ps -q 2>/dev/null)" ]; then
    check_ports "$APP_PORT" "$MATTERMOST_PORT" "$SEARXNG_PORT" "$PHOENIX_PORT" "$ROUNDCUBE_PORT" "$OLLAMA_PORT" || exit 1
  fi
else
  echo "[dry-run] check docker, memory>=12GB, disk>=15GB, ports"
fi

step "2/6 Konfiguration (.env)"
if [ "$DRY" -eq 1 ]; then
  echo "[dry-run] ensure_env example.env .env -> LLM_MODEL=${MODEL:-$DEFAULT_MODEL}"
else
  ensure_env example.env .env "$MODEL" || exit 1
fi

if [ "$RESET" -eq 1 ]; then
  step "Reset"
  if [ "$YES" -eq 0 ] && [ "$DRY" -eq 0 ]; then
    printf 'Alle Container-Daten und var/ loeschen? [y/N] '; read -r ans
    case "$ans" in y|Y|yes) ;; *) err "Abgebrochen."; exit 1;; esac
  fi
  run $COMPOSE down -v
  run rm -rf "$ROOT/var"
fi

step "3/6 Container bauen und starten (erster Start: Images + Modell laden, 10-30 Min.)"
mkdir -p var data/uploads
run $COMPOSE up -d --build || { err "docker compose up fehlgeschlagen. Logs: $COMPOSE logs --tail=50"; exit 1; }

step "4/6 Demo-Daten laden (E-Mails, Chat, Dokumente)"
if [ "$DRY" -eq 0 ]; then
  wait_for_url "Mattermost" "http://localhost:${MATTERMOST_PORT}/api/v4/system/ping" 900 || exit 1
fi
run $COMPOSE run --rm --build --user "$(id -u):$(id -g)" seed || { err "Seed fehlgeschlagen."; exit 1; }

step "5/6 Wissensbasis indexieren (erster Lauf laedt Embedding-Modelle)"
if [ "$DRY" -eq 0 ]; then
  wait_for_url "Wissensassistent" "http://localhost:${APP_PORT}/_stcore/health" 1800 || exit 1
fi
run $COMPOSE exec -T app python -m kmu_rag.ingestion.sync || { err "Synchronisation fehlgeschlagen."; exit 1; }

step "6/6 Fertig"
cat <<EOF
  Wissensassistent : http://localhost:${APP_PORT}
  Webmail          : http://localhost:${ROUNDCUBE_PORT}   (wissen@electric-inc.local / wissen)
  Mattermost       : http://localhost:${MATTERMOST_PORT}
  Phoenix (Traces) : http://localhost:${PHOENIX_PORT}
Stoppen: ./stop.sh   Neu beginnen: ./start.sh --reset
EOF
if [ "$NO_OPEN" -eq 0 ] && [ "$DRY" -eq 0 ]; then
  (open "http://localhost:${APP_PORT}" || xdg-open "http://localhost:${APP_PORT}") >/dev/null 2>&1 || true
fi
```

Implementation notes: the dry-run output must contain the literal strings `compose up`, `seed`, `sync` in that order (the test checks `index()` order), `down -v` for reset, and `LLM_MODEL=<model>`. `$COMPOSE` is intentionally unquoted so it word-splits. The `--model` value in dry-run output must read `LLM_MODEL=llama3.2:3b`.

`stop.sh`:

```bash
#!/usr/bin/env bash
# Stops the demo stack but keeps all data. Delete everything with: ./start.sh --reset
cd "$(dirname "$0")" || exit 1
docker compose -f docker-compose.yml -f docker-compose.mac.yml stop
echo "Gestoppt. Daten bleiben erhalten. Wieder starten: ./start.sh"
```

- [ ] **Step 4: chmod and run tests**

Run: `chmod +x start.sh stop.sh && PYTHONPATH=app:. uv run pytest tests/launcher -q`
Expected: all pass. Also `bash -n start.sh stop.sh`.

- [ ] **Step 5: Commit**

```bash
git add start.sh stop.sh tests/launcher/test_start.py
git commit -m "feat(launcher): start.sh / stop.sh single entry point

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 4: View-models (`ui/flow.py`)

**Files:**
- Create: `app/kmu_rag/ui/flow.py`
- Create: `tests/ui/test_flow.py`

Step names produced by the agents (verified in `agents/*.py`): `route`, `retrieve`, `grade`, `data_analysis`, `web_search`, `generate`, `reflect`, `rewrite`, `give_up`, `legacy_grade`, `error`. `Step.data` for `route` has `route`/`method`; `reflect` has `grounded/relevant/complete/ok`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/ui/test_flow.py
from kmu_rag.types import AnswerResult, Source, Step
from kmu_rag.ui import flow


def result(steps, sources=(), route="internal", gave_up=False, role="user", fallback=None):
    return AnswerResult(id="a" * 32, question="q", role=role, config_name="S2", answer="x", route=route,
                        route_reason="Regel: Test", sources=list(sources), steps=steps, runs=1,
                        gave_up=gave_up, latency_ms=100, fallback_from=fallback)


def S(name, ms=10, **data):
    return Step(name=name, detail="d", data=data, ms=ms)


def src(i, t, roles=("manager", "user"), score=0.5):
    return Source(index=i, source_id=f"{t}:{i}", type=t, title="T", url=None, snippet="s",
                  access_roles=list(roles), score=score)


def test_visited_nodes_internal_route():
    r = result([S("route", method="rules"), S("retrieve"), S("grade"), S("generate"), S("reflect")])
    nodes = {n.id: n.visited for n in flow.flow_nodes(r)}
    assert nodes["manager"] and nodes["retrieval"] and nodes["grader"] and nodes["generator"] and nodes["reflector"]
    assert not nodes["data"] and not nodes["web"] and not nodes["giveup"]
    assert nodes["answer"]


def test_data_route_marks_data_not_retrieval():
    r = result([S("route"), S("data_analysis"), S("generate")], route="data")
    nodes = {n.id: n.visited for n in flow.flow_nodes(r)}
    assert nodes["data"] and not nodes["retrieval"] and nodes["generator"] and nodes["answer"]


def test_giveup_marks_giveup_not_answer():
    r = result([S("route"), S("retrieve"), S("grade"), S("generate"), S("reflect"), S("rewrite"),
                S("retrieve"), S("give_up")], gave_up=True)
    nodes = {n.id: n.visited for n in flow.flow_nodes(r)}
    assert nodes["giveup"] and not nodes["answer"]


def test_dot_marks_visited_edges_and_rewrite_loop():
    r = result([S("route"), S("retrieve"), S("grade"), S("generate"), S("reflect"), S("rewrite"),
                S("retrieve"), S("grade"), S("generate"), S("reflect")])
    dot = flow.to_dot(r)
    assert dot.startswith("digraph")
    assert '"reflector" -> "retrieval"' in dot
    assert "penwidth=2.5" in dot  # a visited edge is emphasised
    assert "<" not in dot.replace("->", "")  # no HTML-like labels, no injected markup


def test_dot_contains_only_constant_labels_and_numbers():
    r = result([S("route", ms=7), S("retrieve", ms=12)])
    dot = flow.to_dot(r)
    assert "7 ms" in dot and "12 ms" in dot
    assert "Regel: Test" not in dot  # untrusted/free text never enters the diagram


def test_source_badges_group_and_count():
    r = result([], sources=[src(1, "pdf"), src(2, "text"), src(3, "mail"), src(4, "csv"), src(5, "web"), src(6, "chat")])
    badges = {b.label: b.count for b in flow.source_badges(r)}
    assert badges == {"Dokumente": 2, "E-Mail": 1, "Daten": 1, "Web": 1, "Chat": 1}


def test_source_badges_empty_when_gave_up():
    assert flow.source_badges(result([], sources=[src(1, "pdf")], gave_up=True)) == []


def test_timeline_rows_labels_and_ms():
    rows = flow.timeline_rows(result([S("route", 5), S("retrieve", 40), S("weird", 1)]))
    assert rows == [{"Schritt": "1. Manager-Agent", "ms": 5}, {"Schritt": "2. Internal-Retrieval-Agent", "ms": 40},
                    {"Schritt": "3. weird", "ms": 1}]


def test_tech_facts_reports_model_preset_rbac_and_fallback():
    r = result([S("route", method="llm")], sources=[src(1, "pdf"), src(2, "mail", roles=("manager",))],
               role="manager", fallback="finetuned")
    facts = dict(flow.tech_facts(r, llm_model="qwen2.5:7b"))
    assert facts["Modell"] == "qwen2.5:7b"
    assert facts["Preset"] == "S2"
    assert "Basis-Embedding" in facts["Embedding"]
    assert "LLM" in facts["Routing-Methode"]
    assert "Manager" in facts["Zugriff (RBAC)"] and "1 nur Manager" in facts["Zugriff (RBAC)"]
```

- [ ] **Step 2: Run, verify failure**

Run: `PYTHONPATH=app:. uv run pytest tests/ui/test_flow.py -q`
Expected: FAIL (module missing).

- [ ] **Step 3: Implement `app/kmu_rag/ui/flow.py`**

```python
"""Pure view-models for the showcase UI: agent-flow graph, source badges, timeline, technical facts.

No Streamlit import. Free text from documents/LLM/web (details, titles, snippets, route_reason) never enters
anything built here: labels come from constants, numbers are ints/floats.
"""
from __future__ import annotations

from dataclasses import dataclass

from kmu_rag.types import AnswerResult

STEP_LABELS = {"route": "Manager-Agent", "retrieve": "Internal-Retrieval-Agent", "grade": "Relevanzprüfung",
               "data_analysis": "Data-Analysis-Agent", "web_search": "Web-Search-Agent",
               "generate": "Antwortgenerierung", "reflect": "Reflektor-Agent", "rewrite": "Umformulierung",
               "give_up": "Abbruch", "legacy_grade": "Prüfung (Prototyp)"}

# step name -> flow node id
_STEP_NODE = {"route": "manager", "retrieve": "retrieval", "grade": "grader", "legacy_grade": "grader",
              "data_analysis": "data", "web_search": "web", "generate": "generator", "reflect": "reflector",
              "rewrite": "reflector", "give_up": "giveup"}

# (id, label, fill colour of a visited node)
_NODES = [("manager", "Manager-Agent\\n(Router)", "#cfe2ff"),
          ("retrieval", "Internal-Retrieval\\n(Hybrid + Rerank)", "#d1e7dd"),
          ("grader", "Relevanz-\\nprüfung", "#d1e7dd"),
          ("data", "Data-Analysis\\n(pandas, Sandbox)", "#e2d9f3"),
          ("web", "Web-Search\\n(SearXNG)", "#ffe5d0"),
          ("generator", "Generator\\n(LLM)", "#cfe2ff"),
          ("reflector", "Reflektor\\n(max. 3 Läufe)", "#fff3cd"),
          ("answer", "Antwort", "#d1e7dd"),
          ("giveup", "Abbruch\\n(Refusal)", "#f8d7da")]
_EDGES = [("manager", "retrieval"), ("manager", "data"), ("manager", "web"), ("retrieval", "grader"),
          ("grader", "generator"), ("data", "generator"), ("web", "generator"), ("generator", "reflector"),
          ("generator", "answer"), ("reflector", "answer"), ("reflector", "retrieval"), ("reflector", "giveup")]

BADGE_GROUPS = {"pdf": ("Dokumente", "blue"), "text": ("Dokumente", "blue"), "csv": ("Daten", "green"),
                "sql": ("Daten", "green"), "mail": ("E-Mail", "orange"), "chat": ("Chat", "violet"),
                "web": ("Web", "red")}


@dataclass(frozen=True)
class FlowNode:
    id: str
    label: str
    fill: str
    visited: bool
    ms: int


@dataclass(frozen=True)
class Badge:
    label: str
    count: int
    color: str


def _sequence(result: AnswerResult) -> list[str]:
    seq: list[str] = []
    for step in result.steps:
        node = _STEP_NODE.get(step.name)
        if node and (not seq or seq[-1] != node):
            seq.append(node)
    if "giveup" not in seq and seq and not result.gave_up and result.steps and result.steps[-1].name != "error":
        seq.append("answer")
    return seq


def _ms_by_node(result: AnswerResult) -> dict[str, int]:
    ms: dict[str, int] = {}
    for step in result.steps:
        node = _STEP_NODE.get(step.name)
        if node:
            ms[node] = ms.get(node, 0) + int(step.ms)
    return ms


def flow_nodes(result: AnswerResult) -> list[FlowNode]:
    seq, ms = set(_sequence(result)), _ms_by_node(result)
    return [FlowNode(i, label, fill, i in seq, ms.get(i, 0)) for i, label, fill in _NODES]


def to_dot(result: AnswerResult) -> str:
    seq = _sequence(result)
    taken = set(zip(seq, seq[1:]))
    lines = ["digraph agents {", '  rankdir=LR; bgcolor="transparent";',
             '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11];',
             '  edge [fontname="Helvetica", fontsize=9];']
    for node in flow_nodes(result):
        if node.visited:
            suffix = f"\\n{node.ms} ms" if node.ms else ""
            lines.append(f'  "{node.id}" [label="{node.label}{suffix}", fillcolor="{node.fill}", color="#212529", penwidth=2];')
        else:
            lines.append(f'  "{node.id}" [label="{node.label}", fillcolor="#f8f9fa", color="#adb5bd", '
                         'fontcolor="#868e96", style="rounded,filled,dashed"];')
    for a, b in _EDGES:
        label = ' label="Umformulierung"' if (a, b) == ("reflector", "retrieval") else ""
        if (a, b) in taken:
            lines.append(f'  "{a}" -> "{b}" [color="#0d6efd", penwidth=2.5{label}];')
        else:
            lines.append(f'  "{a}" -> "{b}" [color="#ced4da", penwidth=1, style=dashed{label}];')
    lines.append("}")
    return "\n".join(lines)


def source_badges(result: AnswerResult) -> list[Badge]:
    if result.gave_up:
        return []
    counts: dict[str, int] = {}
    colors: dict[str, str] = {}
    for s in result.sources:
        label, color = BADGE_GROUPS.get(s.type, ("Sonstige", "gray"))
        counts[label] = counts.get(label, 0) + 1
        colors[label] = color
    return [Badge(label, n, colors[label]) for label, n in counts.items()]


def timeline_rows(result: AnswerResult) -> list[dict]:
    return [{"Schritt": f"{i}. {STEP_LABELS.get(s.name, s.name)}", "ms": int(s.ms)}
            for i, s in enumerate(result.steps, start=1)]


def tech_facts(result: AnswerResult, llm_model: str) -> list[tuple[str, str]]:
    route_step = next((s for s in result.steps if s.name == "route"), None)
    method = route_step.data.get("method") if route_step else None
    manager_only = sum(1 for s in result.sources if set(s.access_roles) == {"manager"})
    embedding = "Basis-Embedding (multilingual-e5-base)" if result.fallback_from else "siehe Preset"
    role = "Manager" if result.role == "manager" else "User"
    scores = [s.score for s in result.sources if s.score is not None]
    facts = [("Modell", llm_model), ("Preset", result.config_name), ("Embedding", embedding),
             ("Routing-Methode", {"rules": "Regeln", "llm": "LLM-Router"}.get(str(method), "–")),
             ("Zugriff (RBAC)", f"{role}; {len(result.sources)} Quellen, {manager_only} nur Manager"),
             ("Reflektor-Durchläufe", str(result.runs)), ("Gesamtlatenz", f"{result.latency_ms / 1000:.1f} s")]
    if scores:
        facts.append(("Retrieval-Score (min/max)", f"{min(scores):.3f} / {max(scores):.3f}"))
    return facts
```

Fix-ups if tests disagree: the test expects the `Zugriff (RBAC)` string to contain `Manager` and `1 nur Manager`; the `Embedding` text to contain `Basis-Embedding`; `Routing-Methode` for `method="llm"` to contain `LLM`. `"<" not in dot` check ignores `->` only; keep labels free of `<`.

- [ ] **Step 4: Run tests, verify pass**

Run: `PYTHONPATH=app:. uv run pytest tests/ui/test_flow.py -q`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/ui/flow.py tests/ui/test_flow.py
git commit -m "feat(ui): view-models for agent flow, badges, timeline, technical facts

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Render the visuals inside every answer

**Files:**
- Create: `app/kmu_rag/ui/flow_view.py`
- Modify: `app/kmu_rag/ui/components.py` (use `STEP_LABELS` from `flow.py`; call new renderers)
- Modify: `tests/ui/test_app.py` (add tests; follow its existing `AppTest` pattern incl. `fake_result` and the autouse `isolated` fixture)

Keys follow the existing convention so Playwright can find them: `st-key-flow_<id>`, `st-key-badges_<id>`, `st-key-tech_<id>`.

- [ ] **Step 1: Write the failing tests** (append to `tests/ui/test_app.py`; reuse `fake_result`, whatever helper the file already uses to run a chat turn, e.g. patching `kmu_rag.ui.views.chat.answer`; copy the pattern from the nearest existing test that asserts on `st-key-sources_`)

```python
def test_answer_shows_badges_flow_and_tech_panel(...existing fixtures...):
    # after one chat turn with fake_result (source type "mail", steps route+reflect)
    # 1. a badge "E-Mail" is rendered as markdown: ":orange-badge[E-Mail ·"
    markdown = " ".join(m.value for m in at.markdown)
    assert ":orange-badge[E-Mail" in markdown
    # 2. the agent-flow graphviz chart exists and highlights the manager node
    dots = [g.proto.spec if hasattr(g, "proto") else "" for g in at.get("graphviz_chart")]
    assert any('"manager"' in d and "penwidth=2" in d for d in dots)
    # 3. the technical facts show model and preset
    assert "Preset" in markdown and "S2" in markdown
```

(Adapt exact accessors to what `AppTest` 1.68 exposes: `at.get("graphviz_chart")` returns generic elements whose `.proto` has the DOT in `.spec`. If the generic accessor differs, assert on `at.main` element types instead. Keep the three assertions.)

- [ ] **Step 2: Run, verify failure**

Run: `PYTHONPATH=app:. uv run pytest tests/ui/test_app.py -q -k badges_flow`
Expected: FAIL.

- [ ] **Step 3: Implement `flow_view.py`**

```python
"""Streamlit rendering of the showcase visuals. Only constants and numbers reach the page (see flow.py)."""
from __future__ import annotations

import streamlit as st

from kmu_rag.settings import get_settings
from kmu_rag.types import AnswerResult
from kmu_rag.ui import flow


def render_badges(result: AnswerResult) -> None:
    badges = flow.source_badges(result)
    with st.container(key=f"badges_{result.id}"):
        if not badges:
            return
        st.markdown(" ".join(f":{b.color}-badge[{b.label} · {b.count}]" for b in badges))


def render_flow(result: AnswerResult) -> None:
    with st.container(key=f"flow_{result.id}"):
        with st.expander("Agenten-Ablauf", expanded=True):
            st.graphviz_chart(flow.to_dot(result), use_container_width=True)
            rows = flow.timeline_rows(result)
            if rows:
                st.caption("Dauer je Schritt (ms)")
                st.bar_chart(rows, x="Schritt", y="ms", horizontal=True, height=40 + 32 * len(rows))


def render_tech(result: AnswerResult) -> None:
    with st.container(key=f"tech_{result.id}"):
        with st.expander("Technische Details", expanded=False):
            for label, value in flow.tech_facts(result, get_settings().llm_model):
                st.markdown(f"**{label}:** {value}")
```

`value` strings contain only constants/ints, except `result.config_name` (a preset name from our own config, but run it through `md_escape` from `ui.state` when building the facts line to stay consistent: `st.markdown(f"**{label}:** {md_escape(value)}")`).

In `components.py`: delete the local `STEP_LABELS` dict and `from kmu_rag.ui.flow import STEP_LABELS`; in `render_answer` after the caption call `render_badges(result)` before `render_sources`, and after `render_sources` call `render_flow(result)` then `render_tech(result)` before `render_steps`. Add a caption under the main caption when `result.fallback_from`: `st.caption("Hinweis: feinabgestimmtes Embedding nicht installiert – Basis-Embedding wird verwendet.")`.

- [ ] **Step 4: Run the whole UI test folder**

Run: `LANGSMITH_TRACING=false PYTHONPATH=app:. uv run pytest tests/ui -q`
Expected: all pass (existing tests still green; if one asserted on the old `STEP_LABELS` import path, update the import only).

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/ui tests/ui
git commit -m "feat(ui): agent-flow diagram, source badges and technical panel per answer

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Demo sidebar, one-click questions, architecture page

**Files:**
- Create: `app/kmu_rag/ui/demo.py`, `app/kmu_rag/ui/views/architecture.py`
- Modify: `app/kmu_rag/ui/views/chat.py`, `app/kmu_rag/ui/streamlit_app.py`
- Create: `tests/ui/test_demo.py`

Question catalogue (wording taken from verified runs in `scripts/screenshots/capture.py` / `testset.yaml`; the Task 10 E2E must confirm each one routes as labelled with the 7B model, and any that does not is reworded there):

| key | role | question | expected route |
|---|---|---|---|
| pdf | user | `Wie viele Krankenstandstage bekommen Mitarbeitende pro Jahr?` | internal |
| mail | user | `Was steht in der E-Mail zum Angebot für die Stadtwerke Innsbruck?` | internal |
| chat | user | `Was wurde im Chat-Kanal #Allgemein zum Sommerfest geschrieben?` | internal |
| data | user | `Which product category has the highest total revenue in the retail sales data?` | data |
| manager-data | manager | `Welcher Lieferant hat im Spend-Analysis-Datensatz die höchsten Gesamtkosten?` | data |
| web | user | `Wie hoch ist der Großglockner?` | web |
| refusal | manager | `Gibt es bei Electric Inc eine Firmenwagen-Regelung?` | none/refusal |

- [ ] **Step 1: Write the failing tests**

```python
# tests/ui/test_demo.py
from kmu_rag.ui import demo


def test_catalogue_is_complete_and_wellformed():
    keys = [d.key for d in demo.DEMO_QUESTIONS]
    assert keys == ["pdf", "mail", "chat", "data", "manager-data", "web", "refusal"]
    for d in demo.DEMO_QUESTIONS:
        assert d.role in ("user", "manager") and d.question.strip() and d.label.strip()
        assert d.expected_route in ("internal", "data", "web", "none")


def test_queue_sets_role_and_question():
    state = {}
    demo.queue_question(state, demo.DEMO_QUESTIONS[4])
    assert state["role"] == "manager"
    assert state["queued_question"] == demo.DEMO_QUESTIONS[4].question


def test_take_queued_question_pops_once():
    state = {"queued_question": "x"}
    assert demo.take_queued_question(state) == "x"
    assert demo.take_queued_question(state) is None
```

and an `AppTest` test: clicking the sidebar button `demo_web` triggers `answer()` (patched with `fake_result`) with `role="user"` and the web question, and the manager-data button sets the radio to manager. Place it in `tests/ui/test_app.py` next to the other chat-turn tests.

- [ ] **Step 2: Run, verify failure**

Run: `PYTHONPATH=app:. uv run pytest tests/ui/test_demo.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement `demo.py`**

```python
"""Demo catalogue: one-click questions that show each route; sidebar renderer."""
from __future__ import annotations

from dataclasses import dataclass
from typing import MutableMapping

import streamlit as st


@dataclass(frozen=True)
class DemoQuestion:
    key: str
    label: str
    role: str
    question: str
    expected_route: str


DEMO_QUESTIONS = [
    DemoQuestion("pdf", "📄 Dokument (PDF)", "user",
                 "Wie viele Krankenstandstage bekommen Mitarbeitende pro Jahr?", "internal"),
    DemoQuestion("mail", "✉️ E-Mail-Thread", "user",
                 "Was steht in der E-Mail zum Angebot für die Stadtwerke Innsbruck?", "internal"),
    DemoQuestion("chat", "💬 Mattermost-Chat", "user",
                 "Was wurde im Chat-Kanal #Allgemein zum Sommerfest geschrieben?", "internal"),
    DemoQuestion("data", "📊 Datenanalyse (CSV)", "user",
                 "Which product category has the highest total revenue in the retail sales data?", "data"),
    DemoQuestion("manager-data", "🔒 Manager-Daten (Spend)", "manager",
                 "Welcher Lieferant hat im Spend-Analysis-Datensatz die höchsten Gesamtkosten?", "data"),
    DemoQuestion("web", "🌐 Websuche", "user", "Wie hoch ist der Großglockner?", "web"),
    DemoQuestion("refusal", "🚫 Nicht beantwortbar", "manager",
                 "Gibt es bei Electric Inc eine Firmenwagen-Regelung?", "none"),
]


def queue_question(state: MutableMapping, item: DemoQuestion) -> None:
    """Button callback: switch role and queue the question for the chat page's next run."""
    state["role"] = item.role
    state["queued_question"] = item.question


def take_queued_question(state: MutableMapping) -> str | None:
    return state.pop("queued_question", None)


def render_sidebar() -> None:
    with st.sidebar:
        st.divider()
        st.subheader("Demo-Fragen")
        st.caption("Ein Klick stellt die Frage – mit passender Rolle.")
        for item in DEMO_QUESTIONS:
            st.button(item.label, key=f"demo_{item.key}", use_container_width=True,
                      on_click=queue_question, args=(st.session_state, item),
                      help=item.question)
```

In `chat.py`: `question = st.chat_input("Frage an die Wissensbasis …", key="chat_input") or demo.take_queued_question(st.session_state)`. Caveat: `queue_question` also changes `role`, whose `on_change=state.reset_chat` does not fire for programmatic changes, but `sync_chat_role()` at the top of `render()` already resets the chat when `chat_role != role`, which is the desired behaviour. In `streamlit_app.py` call `demo.render_sidebar()` after the "Chat leeren" button, and add the architecture page to `st.navigation` (`st.Page(architecture.render, title="Architektur", icon="🧭", url_path="architektur")`).

`architecture.py` renders `st.graphviz_chart` of the static system (UI -> Manager -> {Retrieval, Data, Web} -> Generator -> Reflector; data sources: PDFs, CSV/SQL, GreenMail mail, Mattermost, SearXNG; Ollama, Phoenix) with fixed DOT text, plus a short German table "Agent | Aufgabe | Technik". Use only constant strings.

- [ ] **Step 4: Run all UI tests**

Run: `LANGSMITH_TRACING=false PYTHONPATH=app:. uv run pytest tests/ui -q`
Expected: pass.

- [ ] **Step 5: Commit**

```bash
git add app/kmu_rag/ui tests/ui
git commit -m "feat(ui): demo question sidebar and architecture page

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 7: Hide unavailable presets in expert mode

**Files:**
- Modify: `app/kmu_rag/ui/state.py` (add `available_presets()`), `app/kmu_rag/ui/streamlit_app.py`
- Modify: `tests/ui/test_state.py`

- [ ] **Step 1: Failing test**

```python
def test_available_presets_hides_finetuned_retrieval_presets_without_model(monkeypatch, tmp_path):
    monkeypatch.setenv("EMBED_MODEL_FINETUNED", str(tmp_path / "missing"))
    get_settings.cache_clear()
    names = state.available_presets()
    assert "R4" not in names and "R3" in names and "S2" in names and "S0" in names


def test_available_presets_keeps_all_when_model_exists(monkeypatch, tmp_path):
    (tmp_path / "ft").mkdir()
    monkeypatch.setenv("EMBED_MODEL_FINETUNED", str(tmp_path / "ft"))
    get_settings.cache_clear()
    assert "R4" in state.available_presets()
```

- [ ] **Step 2: Run, verify failure** (`-k available_presets`), then implement

```python
def available_presets() -> list[str]:
    """Preset names usable on this machine: retrieval-only presets that need the fine-tuned model are
    hidden when it is not installed (agent presets S1/S2 fall back to base embeddings by design)."""
    have = Path(get_settings().embed_model_finetuned).exists()
    return [name for name, cfg in cfgmod.PRESETS.items()
            if have or cfg.embedding != "finetuned" or cfg.agents]
```

In `streamlit_app.py` replace `names = list(PRESETS)` with `names = state.available_presets()` (drop the unused `PRESETS` import if flake8 complains).

- [ ] **Step 3: Run tests and commit**

Run: `LANGSMITH_TRACING=false PYTHONPATH=app:. uv run pytest tests/ui -q`
```bash
git add app/kmu_rag/ui tests/ui
git commit -m "feat(ui): hide presets that need the fine-tuned model when it is missing

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 8: README, LICENSE, ignore rules

**Files:**
- Replace: `README.md` (currently the GitLab template)
- Create: `LICENSE` (MIT, `Copyright (c) 2026 Cl3mi`; confirm the copyright holder name with `git config user.name` and use that)
- Modify: `.gitignore` (add `.DS_Store`, `.idea/`, `.vscode/`, `*.log`)

- [ ] **Step 1: Write `README.md`** (German headings are fine, keep English for commands). Required sections, each with concrete content (no placeholders):
  1. What it is (2-3 sentences): local agent-based RAG over a synthetic company's PDFs, CSV/SQL, mail, chat and web; RBAC; reflector.
  2. **Quickstart** (3 lines): `git clone <repo-url> && cd mci-rag-fork`, `./start.sh`, open http://localhost:8501. Use the real clone URL from `git remote get-url origin` converted to HTTPS if it is an SSH URL.
  3. Requirements table: macOS (Apple silicon tested by the author only via reading, see Known limits) / Linux, Docker Desktop >= 4.30 with Compose >= 2.24, **>= 12 GB RAM given to Docker**, ~15 GB free disk, internet for first start.
  4. What happens on first start and how long it takes (images, 4.7 GB model, embedding models, indexing: 10-30 min on a good connection; later starts: seconds).
  5. **Using the demo**: sidebar demo questions, what the Agenten-Ablauf diagram, source badges and Technische Details show, role switch, expert mode presets, links to Roundcube/Mattermost/Phoenix with the demo credentials from `example.env`.
  6. **Screenshot tips**: browser window width, expand "Agenten-Ablauf", architecture page, which demo question shows which route.
  7. Expected speed: CPU-only 7B: tens of seconds to a few minutes per answer (several LLM calls per question); `./start.sh --model llama3.2:3b` for faster answers (weaker routing).
  8. Commands: `./stop.sh`, `./start.sh --reset`, logs (`docker compose -f docker-compose.yml -f docker-compose.mac.yml logs -f app`).
  9. Troubleshooting: Docker not running, RAM too low (Docker Desktop > Settings > Resources), port busy (env var names `APP_PORT`, `MATTERMOST_PORT`, `SEARXNG_PORT`, `PHOENIX_PORT`, `ROUNDCUBE_PORT`, `OLLAMA_PORT`), Mattermost slow on Apple silicon (emulation, first boot up to several minutes), model download interrupted (rerun `./start.sh`), empty mail results (rerun `./start.sh`: seeding is idempotent).
  10. **Known limits**: demo only; no authentication in the UI; default demo passwords are public; Phoenix has no auth; sandbox is prototype-grade; with a 3B-7B model the agent system is not more accurate than the baseline (link `docs/Endbericht_Entwurf.md` section Auswertung); the Apple-silicon path (emulated Mattermost, Docker Desktop memory check, CPU speed) has not been run on real Apple hardware by the author.
  11. Project layout (5 lines), tests command, license.

- [ ] **Step 2: Write `LICENSE`** with the standard MIT text, year 2026.

- [ ] **Step 3: Check links and commands**

Run: `grep -n "start.sh\|8501" README.md | head; ls LICENSE; git check-ignore -v .DS_Store`
Expected: README mentions the commands; LICENSE exists; `.DS_Store` ignored.

- [ ] **Step 4: Commit**

```bash
git add README.md LICENSE .gitignore
git commit -m "docs: public README, MIT license

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 9: Publishing hygiene scan

**Files:**
- Create: `scripts/check_publishable.py`
- Create: `tests/scripts/test_check_publishable.py`

The script scans (a) all tracked files and (b) the added lines of all commits (`git log -p --all`, text only) for: private keys (`-----BEGIN .*PRIVATE KEY-----`), `AKIA[0-9A-Z]{16}`, `ghp_[A-Za-z0-9]{36}`, `hf_[A-Za-z0-9]{30,}`, `sk-[A-Za-z0-9]{32,}`, `LANGSMITH_API_KEY=\S+`/`TAVILY_API_KEY=\S+`/`HUGGINGFACE_API_KEY=\S+` with a non-empty value, tracked `.env` files, tracked files over 20 MB, and the user's email (the account owner's e-mail address) outside `LICENSE`/`README.md` authorship. Allowlist: values in `example.env`/`docker-compose*.yml` that are empty or the documented demo passwords (`Admin-Passw0rd!`, `Electric-Inc-2026!`, `wissen`). Exit 1 with `file:line: kind` lines on findings.

- [ ] **Step 1: Failing tests** using a temporary git repo (`git init` in `tmp_path`, commit a file containing a fake `ghp_` token, run `scan(repo)`, assert one finding; a clean repo returns none; a token added then removed in a later commit is still found via history; a tracked `.env` is found; the demo passwords are not flagged).

```python
from scripts.check_publishable import scan
import subprocess

def git(repo, *a):
    subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True,
                   env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@t", "PATH": __import__("os").environ["PATH"]})

def make_repo(tmp_path):
    git(tmp_path, "init", "-q")
    return tmp_path

def test_finds_token_in_working_tree(tmp_path):
    r = make_repo(tmp_path)
    (r / "a.txt").write_text("x = 'ghp_" + "a" * 36 + "'\n")
    git(r, "add", "."); git(r, "commit", "-qm", "c")
    assert any(f.kind == "github-token" for f in scan(r))

def test_finds_token_only_in_history(tmp_path):
    r = make_repo(tmp_path)
    (r / "a.txt").write_text("hf_" + "b" * 34 + "\n")
    git(r, "add", "."); git(r, "commit", "-qm", "c1")
    (r / "a.txt").write_text("clean\n")
    git(r, "commit", "-qam", "c2")
    assert any(f.kind == "hf-token" and f.where.startswith("history") for f in scan(r))

def test_clean_repo_and_demo_passwords_ok(tmp_path):
    r = make_repo(tmp_path)
    (r / "example.env").write_text("MM_ADMIN_PASSWORD=Admin-Passw0rd!\nTAVILY_API_KEY=\n")
    git(r, "add", "."); git(r, "commit", "-qm", "c")
    assert scan(r) == []

def test_tracked_dotenv_flagged(tmp_path):
    r = make_repo(tmp_path)
    (r / ".env").write_text("A=1\n")
    git(r, "add", "-f", ".env"); git(r, "commit", "-qm", "c")
    assert any(f.kind == "tracked-env" for f in scan(r))
```

- [ ] **Step 2: Run, verify failure; implement** `scan(repo: Path) -> list[Finding]` (`Finding(kind, where, detail)` dataclass; `where` is `"tree:<path>:<line>"` or `"history:<sha>:<path>"`), plus `main()` that scans `.` and prints findings. Use `git ls-files -z`, `git show` for blobs? Keep it simple: tree scan reads tracked files (skip binary via NUL check, skip > 5 MB for regex but flag > 20 MB); history scan runs `git log --all -p --no-color --diff-filter=AM -U0` and inspects lines starting with `+` tracking the current `commit`/`+++ b/` headers.

- [ ] **Step 3: Run tests, then run on the real repo**

Run: `PYTHONPATH=app:. uv run pytest tests/scripts/test_check_publishable.py -q && uv run python scripts/check_publishable.py`
Expected: tests pass. For the real repo: review every finding. Real secrets, a tracked `.env`, or the user's e-mail in files: STOP and report to the user (do not rewrite history yourself; history rewriting needs the user's approval). Benign findings (documented demo values): extend the allowlist with a comment saying why.

- [ ] **Step 4: Commit**

```bash
git add scripts/check_publishable.py tests/scripts/test_check_publishable.py
git commit -m "chore: publishability scan (secrets, tracked .env, large files)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Clean-clone end-to-end verification

No new product code; this proves the whole path. Use an alternate project name and ports so the running dev stack (`kmu-rag`, ports 8501/8065/8082/8080/6006/11435, plus `ollama-dev` on 11434) is untouched.

**Files:**
- Create: `scripts/verify_demo.py` (Playwright; reuse helpers from `scripts/verify_ui.py` for launching/locating where practical)
- Modify: `app/kmu_rag/ui/demo.py` only if a demo question misroutes (reword and re-run)
- Create: `results/demo-e2e/` (gitignored working output; copy the final report to `docs/DEMO_VERIFICATION.md` and commit that)

- [ ] **Step 1: Clean clone**

```bash
rm -rf /tmp/kmu-demo-clone && git clone /home/clemi/mci/mci-rag-fork /tmp/kmu-demo-clone
cd /tmp/kmu-demo-clone && git checkout feat/public-demo-launcher
test ! -e .env && test ! -d var && test ! -d models && echo "really clean"
```
Expected: `really clean`. (Local clone proves that everything needed is tracked: data, seed fixtures, compose files.)

- [ ] **Step 2: Ask the user before the heavy run.** The run pulls Docker images already cached locally, but starts a second Ollama (CPU, ~5 GB RAM with qwen2.5:7b) next to the dev stack. State this and ask for a go-ahead; offer `--model llama3.2:3b` for the full flow and one 7B question as a smoke test (the 7B model is already in the `ollama` volume of the dev stack but a second project has its own volume and would pull 4.7 GB again, which is a large download that the guardrails require asking about).

- [ ] **Step 3: Run the launcher** (project name and ports shifted)

```bash
cd /tmp/kmu-demo-clone
COMPOSE_PROJECT_NAME=kmu-demo APP_PORT=18501 MATTERMOST_PORT=18065 SEARXNG_PORT=18080 PHOENIX_PORT=16006 \
ROUNDCUBE_PORT=18082 OLLAMA_PORT=21435 setsid nohup ./start.sh --no-open --model llama3.2:3b \
  > /tmp/kmu-demo-start.log 2>&1 & disown
```
Monitor the log for `==> 6/6 Fertig` (use a Monitor on `grep -q "6/6 Fertig"` with a run-exit marker; arms are limited to 30 min, re-arm as needed). Expected: exit 0, all six steps printed, URLs shown with the shifted ports. If a step fails, fix the root cause in `start.sh`/compose, commit the fix, re-run from Step 1.

Check: `docker compose -p kmu-demo ps` shows all services healthy/running; `curl -fs http://localhost:18501/_stcore/health` returns `ok`; `ls /tmp/kmu-demo-clone/var/index` exists; no `rag-lab-*` or `kmu-rag-*` container was touched (`docker ps` before/after).

- [ ] **Step 4: Idempotency**: run `./start.sh --no-open` again with the same env; expected exit 0 in well under 2 minutes and no re-pulls (`grep -c "pulling" log` is 0), no duplicated seed (`seed` output "0 message(s) appended" and "0 post(s) created").

- [ ] **Step 5: UI verification with Playwright against http://localhost:18501.** `scripts/verify_demo.py` for each demo button: click it, wait for the answer (timeout 240 s), then assert and record: the `st-key-flow_*` graphviz element exists, at least the Manager node is highlighted (DOT contains `penwidth=2`), `st-key-badges_*` shows a badge matching the expected source group (pdf -> Dokumente, mail -> E-Mail, chat -> Chat, data -> Daten, web -> Web; refusal -> none), the "Route:" caption matches `expected_route` when the answer is not a refusal, and `st-key-tech_*` contains the model name. Take a screenshot of every answer into `results/demo-e2e/`. Questions whose route differs: with the 3B model that is a model limitation, so retry up to 3 times, and report the rate honestly; a question that fails 3/3 gets reworded in `demo.py` (re-test) or, failing that, listed as flaky in the README.

Also assert: the Architektur page renders its graph; the role radio switches to Manager after clicking the manager-data button; a non-manager answer never shows a `nur Manager` source card.

- [ ] **Step 6: 7B smoke test (only if the user approved the download in Step 2):** `./start.sh --no-open --model qwen2.5:7b` against the same project, ask the pdf demo question once through Playwright, record the latency from the caption ("Antwortzeit") in the report. This is the only on-CPU 7B latency datapoint available here and is NOT an Apple M4 measurement; say so.

- [ ] **Step 7: Tear down** only what this task created: `COMPOSE_PROJECT_NAME=kmu-demo ... docker compose -f docker-compose.yml -f docker-compose.mac.yml down -v` in `/tmp/kmu-demo-clone`, then `rm -rf /tmp/kmu-demo-clone`. Verify the dev stack is still healthy (`curl -fs http://localhost:8501/_stcore/health`) and `ollama-dev` still runs.

- [ ] **Step 8: Write `docs/DEMO_VERIFICATION.md`** (what was run, exact commands, outcomes per demo question, timings, screenshots list, what is NOT verified: real Apple silicon, Docker Desktop memory check, emulated Mattermost) and commit with the fixes and `scripts/verify_demo.py`.

```bash
git add scripts/verify_demo.py docs/DEMO_VERIFICATION.md app docker-compose*.yml start.sh scripts/launcher
git commit -m "test(demo): clean-clone end-to-end verification of start.sh

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Final checks and checkpoint

- [ ] **Step 1: Full unit suite**

Run: `LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false PYTHONPATH=app:. uv run pytest -q`
Expected: all pass (previous baseline 747 passed, 2 deselected, plus the new tests).

- [ ] **Step 2: Re-run the existing live UI checks on the dev stack** (the new UI components must not break them): rebuild the app image (`docker compose build app && docker compose up -d app`, dev stack only, the compose file is unchanged for that stack apart from parameterised ports with identical defaults), then `VAR_DIR=var/host OLLAMA_URL=http://localhost:11435 uv run python scripts/verify_ui.py --steps 1,2,3,4,5,6,7,8`. Fix regressions (for example selectors that matched `Entscheidungsweg` counts) in the check scripts or UI, not by weakening assertions.

- [ ] **Step 3: `uv run python scripts/check_publishable.py`** once more on the final tree: clean.

- [ ] **Step 4: Update `docs/superpowers/plans/2026-12-13-endbericht/STATE.md`** with a short "Public demo launcher" checkpoint (branch, commits, test counts, E2E result, limits) and commit.

- [ ] **Step 5: Report to the user** with the evidence (test counts, E2E table, screenshots path, limits) and ask whether to push `feat/public-demo-launcher` and in which remote/visibility. Do not push without approval.

---

## Self-review

**Spec coverage:** `start.sh`/`stop.sh` + flags + preflight (Tasks 1, 3); Mac override, amd64 Mattermost, GPU drop (Task 2); `.env` creation and model selection (Tasks 1, 3); seed idempotence/sync trigger/waits (Task 3); preset visibility + base-embedding fallback caption (Tasks 5, 7; default-preset change dropped, see Deviations); agent-flow diagram, badges, timeline, tech panel (Tasks 4, 5); demo sidebar, role switch, architecture page (Task 6); README, LICENSE (Task 8); publishing hygiene (Task 9); unit tests, compose validation, clean-clone E2E, untested-on-Apple documented (Tasks 1-3, 10, 8); no push without approval (Tasks 10, 11).

**Placeholder scan:** the Task 5 and Task 6 `AppTest` steps tell the implementer to copy the existing fixture/accessor pattern in `tests/ui/test_app.py`; they do give the assertions to make. README content is specified section by section. No TBD/TODO.

**Type consistency:** `flow_nodes/to_dot/source_badges/timeline_rows/tech_facts/STEP_LABELS/Badge/FlowNode` defined in Task 4 and used unchanged in Task 5; `DemoQuestion/DEMO_QUESTIONS/queue_question/take_queued_question/render_sidebar` defined and used in Task 6; `available_presets` defined and used in Task 7; shell functions `check_docker/check_memory/check_disk/check_ports/ensure_env/wait_for_url` defined in Task 1 and used in Task 3 with the same signatures.
