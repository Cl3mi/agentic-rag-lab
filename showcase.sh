#!/usr/bin/env bash
# Starts a tiny static web server (BusyBox httpd, ~4 MB image) that serves showcase/dist/index.html
# at http://localhost:<port>. Usage: ./showcase.sh [start|stop|status] [--port N] [--no-open]
# Bash 3.2 compatible (macOS).
set -u
ROOT=$(cd "$(dirname "$0")" && pwd)
cd "$ROOT" || exit 1
NAME=kmu-showcase
IMAGE=busybox:1.37.0
PORT=${PORT:-8088}
ACTION=start
OPEN=1

while [ $# -gt 0 ]; do
  case "$1" in
    start|stop|status) ACTION=$1; shift;;
    --port) [ $# -ge 2 ] || { echo "--port braucht einen Wert" >&2; exit 2; }; PORT=$2; shift 2;;
    --no-open) OPEN=0; shift;;
    -h|--help)
      echo "Usage: ./showcase.sh [start|stop|status] [--port N] [--no-open]   (default port 8088)"; exit 0;;
    *) echo "Unbekannte Option: $1 (siehe --help)" >&2; exit 2;;
  esac
done
case "$PORT" in ''|*[!0-9]*) echo "Ungueltiger Port: $PORT" >&2; exit 2;; esac

if ! command -v docker >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
  echo "Docker laeuft nicht. Bitte Docker Desktop starten und ./showcase.sh erneut ausfuehren." >&2
  exit 1
fi

running() { [ -n "$(docker ps -q --filter "name=^${NAME}$")" ]; }

case "$ACTION" in
  stop)
    docker rm -f "$NAME" >/dev/null 2>&1 && echo "Gestoppt." || echo "Lief nicht."
    exit 0;;
  status)
    if running; then echo "laeuft: $(docker port "$NAME" 80/tcp | head -n1)"; else echo "gestoppt"; fi
    exit 0;;
esac

[ -f showcase/dist/index.html ] || { echo "showcase/dist/index.html fehlt (python3 showcase/build.py)." >&2; exit 1; }
docker rm -f "$NAME" >/dev/null 2>&1
if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1 && [ -n "$(lsof -nP -iTCP:"$PORT" -sTCP:LISTEN 2>/dev/null)" ]; then
  echo "Port $PORT ist belegt. Anderen Port waehlen: ./showcase.sh --port 8099" >&2
  exit 1
fi
# Read-only, tiny limits: it only serves one static file.
docker run -d --name "$NAME" --restart no --read-only --memory 32m --cpus 0.25 \
  -p "127.0.0.1:${PORT}:80" -v "$ROOT/showcase/dist:/www:ro" "$IMAGE" httpd -f -p 80 -h /www >/dev/null || exit 1
n=0
until curl -fsS -o /dev/null "http://localhost:${PORT}/" 2>/dev/null; do
  n=$((n + 1)); [ "$n" -ge 40 ] && { echo "Server antwortet nicht. Logs: docker logs $NAME" >&2; exit 1; }
  sleep 0.25
done
echo "Bereit: http://localhost:${PORT}   (Stoppen: ./showcase.sh stop)"
if [ "$OPEN" -eq 1 ]; then (open "http://localhost:${PORT}" || xdg-open "http://localhost:${PORT}") >/dev/null 2>&1 || true; fi
