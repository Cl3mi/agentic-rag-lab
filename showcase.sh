#!/usr/bin/env bash
# Static application page (BusyBox httpd, ~4 MB image) at http://localhost:<port>.
#
#   ./showcase.sh                  run in the foreground: start, open the browser, Ctrl+C stops AND removes the container
#   ./showcase.sh start            start detached (the container removes itself when it stops)
#   ./showcase.sh stop [--purge]   stop and remove the container (--purge: also remove the BusyBox image)
#   ./showcase.sh status
# Options: --port N (default 8088)  --no-open
# Bash 3.2 compatible (macOS).
set -u
ROOT=$(cd "$(dirname "$0")" && pwd)
cd "$ROOT" || exit 1
NAME=kmu-showcase
IMAGE=busybox:1.37.0
PORT=${PORT:-8088}
ACTION=run
OPEN=1
PURGE=0

while [ $# -gt 0 ]; do
  case "$1" in
    run|start|stop|status) ACTION=$1; shift;;
    --purge) PURGE=1; shift;;
    --port) [ $# -ge 2 ] || { echo "--port braucht einen Wert" >&2; exit 2; }; PORT=$2; shift 2;;
    --no-open) OPEN=0; shift;;
    -h|--help)
      sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0;;
    *) echo "Unbekannte Option: $1 (siehe --help)" >&2; exit 2;;
  esac
done
case "$PORT" in ''|*[!0-9]*) echo "Ungueltiger Port: $PORT" >&2; exit 2;; esac

if ! command -v docker >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
  echo "Docker laeuft nicht. Bitte Docker Desktop starten und den Befehl erneut ausfuehren." >&2
  exit 1
fi

running() { [ -n "$(docker ps -q --filter "name=^${NAME}$")" ]; }
remove() { docker rm -f "$NAME" >/dev/null 2>&1; }

if [ "$ACTION" = stop ]; then
  if remove; then echo "Gestoppt und entfernt."; else echo "Lief nicht."; fi
  [ "$PURGE" -eq 1 ] && docker rmi "$IMAGE" >/dev/null 2>&1 && echo "Image $IMAGE entfernt."
  exit 0
fi
if [ "$ACTION" = status ]; then
  if running; then echo "laeuft: $(docker port "$NAME" 80/tcp | head -n1)"; else echo "gestoppt"; fi
  exit 0
fi

[ -f showcase/dist/index.html ] || { echo "showcase/dist/index.html fehlt (python3 showcase/build.py)." >&2; exit 1; }
remove
if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1 && [ -n "$(lsof -nP -iTCP:"$PORT" -sTCP:LISTEN 2>/dev/null)" ]; then
  echo "Port $PORT ist belegt. Anderen Port waehlen: ./showcase.sh --port 8099" >&2
  exit 1
fi
# --rm: the container deletes itself on stop. Read-only and tiny limits: it only serves one static file.
docker run -d --rm --name "$NAME" --restart no --read-only --memory 32m --cpus 0.25 \
  -p "127.0.0.1:${PORT}:80" -v "$ROOT/showcase/dist:/www:ro" "$IMAGE" httpd -f -p 80 -h /www >/dev/null || exit 1
n=0
until curl -fsS -o /dev/null "http://localhost:${PORT}/" 2>/dev/null; do
  n=$((n + 1)); [ "$n" -ge 40 ] && { echo "Server antwortet nicht. Logs: docker logs $NAME" >&2; remove; exit 1; }
  sleep 0.25
done
URL="http://localhost:${PORT}"
if [ "$OPEN" -eq 1 ]; then (open "$URL" || xdg-open "$URL") >/dev/null 2>&1 || true; fi

if [ "$ACTION" = start ]; then
  echo "Bereit: $URL   (Stoppen: ./showcase.sh stop)"
  exit 0
fi

# run: stay in the foreground; Ctrl+C (or closing the terminal) removes the container.
trap 'echo; remove; echo "Gestoppt und entfernt."; exit 0' INT TERM HUP
echo "Bereit: $URL"
echo "Beenden mit Strg+C: der Container wird dabei gestoppt und geloescht."
while running; do sleep 1; done
echo "Container wurde beendet."
