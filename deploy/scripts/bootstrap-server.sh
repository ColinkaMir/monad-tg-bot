#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/monat-tg-bot}"
APP_USER="${APP_USER:-monat}"
PYTHON_BIN="${PYTHON_BIN:-python3.11}"

echo "[1/5] Ensuring app user and directory"
id -u "$APP_USER" >/dev/null 2>&1 || sudo useradd -r -m -d "$APP_DIR" -s /bin/bash "$APP_USER"
sudo mkdir -p "$APP_DIR"
sudo chown -R "$APP_USER:$APP_USER" "$APP_DIR"

echo "[2/5] Installing base packages"
sudo apt update
sudo apt install -y git "$PYTHON_BIN" python3-pip python3.11-venv nginx redis-server postgresql postgresql-contrib

echo "[3/5] Creating virtual environment"
sudo -u "$APP_USER" "$PYTHON_BIN" -m venv "$APP_DIR/.venv"
sudo -u "$APP_USER" "$APP_DIR/.venv/bin/pip" install --upgrade pip

echo "[4/5] Installing app"
cd "$APP_DIR"
sudo -u "$APP_USER" "$APP_DIR/.venv/bin/pip" install .

echo "[5/5] Bootstrap completed"
echo "Next: create .env, run alembic upgrade head, install systemd units, configure nginx."

