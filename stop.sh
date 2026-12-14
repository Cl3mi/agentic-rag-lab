#!/usr/bin/env bash
# Stops the demo stack but keeps all data. Delete everything with: ./start.sh --reset
cd "$(dirname "$0")" || exit 1
docker compose -f docker-compose.yml -f docker-compose.mac.yml stop
echo "Gestoppt. Daten bleiben erhalten. Wieder starten: ./start.sh"
