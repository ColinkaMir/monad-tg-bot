# Ubuntu/VPS Deploy Checklist

## 1. Prepare host

Run on Ubuntu 22.04+:

```bash
sudo apt update
sudo apt install -y git python3.11 python3.11-venv python3-pip redis-server postgresql postgresql-contrib
```

If you want Docker-based deploy instead:

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
```

## 2. Create app user and directory

```bash
sudo useradd -r -m -d /opt/monat-tg-bot -s /bin/bash monat || true
sudo mkdir -p /opt/monat-tg-bot
sudo chown -R monat:monat /opt/monat-tg-bot
```

## 3. Copy project

```bash
sudo -u monat git clone <your-repo-url> /opt/monat-tg-bot
cd /opt/monat-tg-bot
```

If the repo is already there:

```bash
cd /opt/monat-tg-bot
sudo -u monat git pull
```

## 4. Create `.env`

Use the production template:

```bash
cp prod.env.example .env
```

Fill in at minimum:

- `TELEGRAM_BOT_TOKEN`
- `DATABASE_URL`
- `REDIS_URL`
- `REFERENCE_RPC_URL`

If you use Docker Compose with bundled PostgreSQL and Redis, use:

```env
DATABASE_URL=postgresql+asyncpg://monat_user:<password>@postgres:5432/monat_tg_bot
REDIS_URL=redis://redis:6379/0
```

If PostgreSQL and Redis run on the same host without Docker, typical values are:

```env
DATABASE_URL=postgresql+asyncpg://monat_user:<password>@127.0.0.1:5432/monat_tg_bot
REDIS_URL=redis://127.0.0.1:6379/0
```

## 5. Python/venv deployment

```bash
sudo -u monat python3.11 -m venv /opt/monat-tg-bot/.venv
sudo -u monat /opt/monat-tg-bot/.venv/bin/pip install --upgrade pip
sudo -u monat /opt/monat-tg-bot/.venv/bin/pip install .
```

Run migrations:

```bash
cd /opt/monat-tg-bot
sudo -u monat env $(grep -v '^#' .env | xargs) /opt/monat-tg-bot/.venv/bin/alembic upgrade head
```

## 6. PostgreSQL bootstrap

Example:

```bash
sudo -u postgres psql
CREATE USER monat_user WITH PASSWORD '<strong-password>';
CREATE DATABASE monat_tg_bot OWNER monat_user;
\q
```

## 7. Install systemd units

Copy unit templates:

```bash
sudo cp deploy/systemd/monat-api.service /etc/systemd/system/
sudo cp deploy/systemd/monat-bot.service /etc/systemd/system/
sudo cp deploy/systemd/monat-worker.service /etc/systemd/system/
```

Reload and enable:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now monat-api.service
sudo systemctl enable --now monat-bot.service
sudo systemctl enable --now monat-worker.service
```

Check status:

```bash
sudo systemctl status monat-api.service --no-pager
sudo systemctl status monat-bot.service --no-pager
sudo systemctl status monat-worker.service --no-pager
```

Server-side helper scripts are available:

```bash
bash deploy/scripts/bootstrap-server.sh
bash deploy/scripts/migrate.sh
bash deploy/scripts/install-systemd.sh
bash deploy/scripts/install-nginx.sh
bash deploy/scripts/restart-services.sh
bash deploy/scripts/smoke-test.sh
```

## 8. Docker deployment

If you prefer Docker Compose:

```bash
cp prod.env.example .env
docker compose -f docker-compose.prod.yml up -d --build
```

If you want bundled PostgreSQL and Redis inside the compose stack:

```bash
docker compose -f docker-compose.prod.yml --profile with-db --profile with-redis up -d --build
```

For this bundled Docker mode, keep `DATABASE_URL` pointed to `postgres` and `REDIS_URL` pointed to `redis` inside `.env`.

## 9. Reverse proxy

For public API exposure, put Nginx or Caddy in front of `127.0.0.1:8000`.

Recommended:

- bind app only on localhost behind reverse proxy;
- terminate TLS at proxy;
- restrict API if it is not meant to be public.

## 10. Post-deploy checks

Verify:

- `curl http://127.0.0.1:8000/health`
- Telegram bot responds to `/start`
- worker writes logs and creates snapshots
- PostgreSQL has tables after migrations
- `REFERENCE_RPC_URL` is reachable from server

## 11. Common failure points

- wrong `TELEGRAM_BOT_TOKEN`
- wrong `DATABASE_URL`
- `REFERENCE_RPC_URL` blocked or invalid
- `.env` not readable by service user
- venv path in `systemd` units does not match actual install path
- PostgreSQL user/database not created

## 12. From Windows workstation

There is also a local helper script:

- [deploy-vps.ps1](../scripts/deploy-vps.ps1)

Example:

```powershell
.\scripts\deploy-vps.ps1 -Host your-vps.example.com -User root
```
