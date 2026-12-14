#!/usr/bin/env bash
# Stops the demo stack (GPU or CPU mode) but keeps all data. Delete everything with: ./start.sh --reset
cd "$(dirname "$0")" || exit 1
# The base file declares every service, so stop works regardless of the mode start.sh used.
docker compose -f docker-compose.yml stop
echo "Gestoppt. Daten bleiben erhalten. Wieder starten: ./start.sh"
