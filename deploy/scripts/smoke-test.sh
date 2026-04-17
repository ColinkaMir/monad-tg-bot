#!/usr/bin/env bash
set -euo pipefail

APP_HOST="${APP_HOST:-127.0.0.1}"
APP_PORT="${APP_PORT:-8000}"

echo "== API health =="
curl -fsS "http://${APP_HOST}:${APP_PORT}/health"
echo

echo "== systemd statuses =="
sudo systemctl is-active monat-api.service
sudo systemctl is-active monat-bot.service
sudo systemctl is-active monat-worker.service

echo "== recent logs =="
sudo journalctl -u monat-api.service -n 20 --no-pager
sudo journalctl -u monat-worker.service -n 20 --no-pager

