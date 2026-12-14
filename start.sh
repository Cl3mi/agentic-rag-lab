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
GREENMAIL_SMTP_PORT=${GREENMAIL_SMTP_PORT:-3025}; GREENMAIL_IMAP_PORT=${GREENMAIL_IMAP_PORT:-3143}
export APP_PORT MATTERMOST_PORT SEARXNG_PORT PHOENIX_PORT ROUNDCUBE_PORT OLLAMA_PORT GREENMAIL_SMTP_PORT GREENMAIL_IMAP_PORT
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

COMPOSE_FILES="-f docker-compose.yml -f docker-compose.mac.yml"
step() { printf '\n==> %s\n' "$*"; }
run() { if [ "$DRY" -eq 1 ]; then printf '[dry-run] %s\n' "$*"; else "$@"; fi; }
# dc <compose args>: docker compose with the Mac override (printed, not executed, under --dry-run)
dc() {
  if [ "$DRY" -eq 1 ]; then
    printf '[dry-run] docker compose %s   (files: %s)\n' "$*" "$COMPOSE_FILES"
  else
    # shellcheck disable=SC2086
    docker compose $COMPOSE_FILES "$@"
  fi
}

step "1/6 Voraussetzungen pruefen"
if [ "$DRY" -eq 0 ]; then
  check_docker || exit 1
  check_memory 12 || exit 1
  check_disk 15 || exit 1
  if [ -z "$(dc ps -q 2>/dev/null)" ]; then
    check_ports "$APP_PORT" "$MATTERMOST_PORT" "$SEARXNG_PORT" "$PHOENIX_PORT" "$ROUNDCUBE_PORT" "$OLLAMA_PORT" "$GREENMAIL_SMTP_PORT" "$GREENMAIL_IMAP_PORT" || exit 1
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
  dc down -v
  run rm -rf "$ROOT/var"
fi

# Resource caps (see docker-compose.mac.yml): never let the demo take the whole machine.
if [ "$DRY" -eq 1 ]; then
  EFFECTIVE_MODEL=${MODEL:-$DEFAULT_MODEL}; NCPU=
else
  EFFECTIVE_MODEL=$(sed -n 's/^LLM_MODEL=//p' .env | tail -n1); NCPU=$(docker info --format '{{.NCPU}}' 2>/dev/null)
fi
OLLAMA_CPUS=${OLLAMA_CPUS:-$(default_cpus "$NCPU")}
OLLAMA_MEM_LIMIT=${OLLAMA_MEM_LIMIT:-$(default_ollama_mem "${EFFECTIVE_MODEL:-$DEFAULT_MODEL}")}
export OLLAMA_CPUS OLLAMA_MEM_LIMIT
echo "Ressourcen-Limits: Ollama ${OLLAMA_CPUS} CPU / ${OLLAMA_MEM_LIMIT} RAM (anpassbar: OLLAMA_CPUS, OLLAMA_MEM_LIMIT)"

step "3/6 Container bauen und starten (erster Start: Images + Modell laden, 10-30 Min.)"
run mkdir -p var data/uploads
dc up -d --build || { err "docker compose up fehlgeschlagen. Logs: docker compose logs --tail=50"; exit 1; }

step "4/6 Demo-Daten laden (E-Mails, Chat, Dokumente)"
if [ "$DRY" -eq 0 ]; then
  wait_for_url "Mattermost" "http://localhost:${MATTERMOST_PORT}/api/v4/system/ping" 900 || exit 1
fi
dc run --rm --build --user "$(id -u):$(id -g)" seed || { err "Seed fehlgeschlagen."; exit 1; }

step "5/6 Wissensbasis indexieren (erster Lauf laedt Embedding-Modelle)"
if [ "$DRY" -eq 0 ]; then
  wait_for_url "Wissensassistent" "http://localhost:${APP_PORT}/_stcore/health" 1800 || exit 1
fi
dc exec -T app python -m kmu_rag.ingestion.sync || { err "Synchronisation fehlgeschlagen."; exit 1; }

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
