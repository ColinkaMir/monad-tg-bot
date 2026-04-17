#!/usr/bin/env bash
set -euo pipefail

sudo systemctl restart monat-api.service
sudo systemctl restart monat-bot.service
sudo systemctl restart monat-worker.service

sudo systemctl --no-pager --full status monat-api.service || true
sudo systemctl --no-pager --full status monat-bot.service || true
sudo systemctl --no-pager --full status monat-worker.service || true

