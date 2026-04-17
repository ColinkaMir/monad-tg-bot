#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/monat-tg-bot}"
APP_USER="${APP_USER:-monat}"

cd "$APP_DIR"
sudo -u "$APP_USER" env $(grep -v '^#' .env | xargs) "$APP_DIR/.venv/bin/alembic" upgrade head

