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

# default_cpus <ncpu>: half of the Docker VM's cores for Ollama (at least 2, never more than ncpu)
default_cpus() {
  local n=$1 half
  case "$n" in ''|*[!0-9]*|0) echo 2; return 0;; esac
  half=$((n / 2))
  [ "$half" -lt 2 ] && half=2
  [ "$half" -gt "$n" ] && half=$n
  echo "$half"
}

# default_ollama_mem <model>: memory cap for the Ollama container (weights + KV cache + headroom)
default_ollama_mem() {
  case "$1" in
    *70b*|*72b*|*34b*|*32b*|*27b*) echo 40g;;
    *14b*|*13b*|*12b*|*9b*|*8b*|*7b*) echo 8g;;
    *) echo 4g;;
  esac
}

# detect_gpu: prints "nvidia" only if an NVIDIA GPU is visible AND Docker can hand it to containers, else "cpu".
# Docker exposes the GPU either as an "nvidia" runtime (classic nvidia-container-runtime) or as a CDI device
# "nvidia.com/gpu=..." (current nvidia-container-toolkit); both show up in plain `docker info` output.
detect_gpu() {
  if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1 \
     && docker info 2>/dev/null | grep -qi nvidia; then
    echo nvidia
  else
    echo cpu
  fi
}

# gpu_vram_mb: total VRAM of GPU 0 in MiB (empty if unavailable)
gpu_vram_mb() {
  local v
  v=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | head -n1 | tr -d '[:space:]')
  case "$v" in ''|*[!0-9]*) return 0;; esac
  echo "$v"
}

# default_model_for <mode> <vram_mb>: cpu -> 7B; nvidia with >= 8000 MiB -> 7B, else the 3B model
default_model_for() {
  local mode=$1 vram=$2
  case "$vram" in ''|*[!0-9]*) vram=0;; esac
  if [ "$mode" = "nvidia" ] && [ "$vram" -lt 8000 ]; then
    echo "llama3.2:3b"
  else
    echo "qwen2.5:7b"
  fi
}
