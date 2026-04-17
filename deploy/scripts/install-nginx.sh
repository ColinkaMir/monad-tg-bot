#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/monat-tg-bot}"
NGINX_SITE_NAME="${NGINX_SITE_NAME:-monat-api}"

sudo cp "$APP_DIR/deploy/nginx/monat-api.conf" "/etc/nginx/sites-available/$NGINX_SITE_NAME"
sudo ln -sf "/etc/nginx/sites-available/$NGINX_SITE_NAME" "/etc/nginx/sites-enabled/$NGINX_SITE_NAME"
sudo nginx -t
sudo systemctl restart nginx

echo "nginx config installed as $NGINX_SITE_NAME"

