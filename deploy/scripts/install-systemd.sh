#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/monat-tg-bot}"

sudo cp "$APP_DIR/deploy/systemd/monat-api.service" /etc/systemd/system/
sudo cp "$APP_DIR/deploy/systemd/monat-bot.service" /etc/systemd/system/
sudo cp "$APP_DIR/deploy/systemd/monat-worker.service" /etc/systemd/system/

sudo systemctl daemon-reload
sudo systemctl enable monat-api.service
sudo systemctl enable monat-bot.service
sudo systemctl enable monat-worker.service

echo "systemd units installed and enabled"

