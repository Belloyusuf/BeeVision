# BeeVision — Deployment Guide

**Version:** 1.0.0
**Status:** Stage 7 — Production Ready
**Last Updated:** 2026-11-28
**Prepared by:** Beesolvix Consulting & Solutions

---

## 1. Prerequisites

Before deploying BeeVision in production, confirm the following:

| Requirement | Minimum | Notes |
|---|---|---|
| OS | Ubuntu 22.04 LTS | RHEL 8+ also supported |
| Docker Engine | 24.x | `docker info` must succeed |
| Docker Compose | v2.x (plugin) | `docker compose version` |
| RAM | 16 GB | 32 GB recommended |
| CPU | 8 vCPU | 16 vCPU recommended |
| Disk (data) | 500 GB SSD | Separate from OS disk |
| TLS certificate | Valid cert + key | PEM format |
| DNS | FQDN resolving to this server | Required for TLS |
| Git | 2.x | For deployment tagging |

All secrets must be prepared before the first deployment. See §3.

---

## 2. First-Time Server Setup

```bash
# 1. Install Docker Engine
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
newgrp docker

# 2. Clone the repository
sudo mkdir -p /opt/beevision
sudo chown $USER:$USER /opt/beevision
git clone https://github.com/Belloyusuf/BeeVision.git /opt/beevision
cd /opt/beevision

# 3. Create data directories
mkdir -p /opt/beevision/backups/{db,config,evidence}
mkdir -p /opt/beevision/logs/security

# 4. Install MinIO client (for evidence backups)
curl -sO https://dl.min.io/client/mc/release/linux-amd64/mc
chmod +x mc && sudo mv mc /usr/local/bin/

# 5. Install cron schedule
sudo cp docker/cron/beevision-cron /etc/cron.d/beevision
sudo chmod 644 /etc/cron.d/beevision
```

---

## 3. Environment Configuration

```bash
# Copy the example file and fill in ALL required values
cp .env.example .env
chmod 600 .env   # only owner can read
```

Required values to generate before filling:

```bash
# Django SECRET_KEY
python3 -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"

# Camera credential encryption key (Fernet)
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# Backup encryption key (any strong passphrase — store in a password manager)
openssl rand -base64 32
```

Additional variables needed in `.env` for production (not in `.env.example`):

```bash
# Redis password (must match REDIS_URL)
REDIS_PASSWORD=<strong-random-password>
REDIS_URL=redis://:${REDIS_PASSWORD}@redis:6379/0

# TLS certificate paths (host paths, mounted as volumes)
TLS_CERT_PATH=/etc/ssl/beevision/cert.pem
TLS_KEY_PATH=/etc/ssl/beevision/key.pem

# Server domain (used by Grafana and security headers)
BEEVISION_DOMAIN=beevision.yourdomain.gov.ng

# Grafana admin password
GRAFANA_ADMIN_PASSWORD=<strong-random-password>

# Gunicorn worker count (default: 4; set to 2×CPU+1 for production)
GUNICORN_WORKERS=9

# AI Service token (internal service-to-service)
AI_SERVICE_API_TOKEN=<strong-random-token>

# Backup destination (optional)
BACKUP_ENCRYPTION_KEY=<passphrase-from-above>
BACKUP_REMOTE_HOST=backup.yourdomain.gov.ng
BACKUP_REMOTE_PATH=/backups/beevision
BACKUP_REMOTE_USER=beevision
```

---

## 4. TLS Certificate Setup

```bash
# Option A: Let's Encrypt (requires domain with public DNS)
sudo apt install certbot
certbot certonly --standalone -d beevision.yourdomain.gov.ng
sudo mkdir -p /etc/ssl/beevision
sudo cp /etc/letsencrypt/live/beevision.yourdomain.gov.ng/fullchain.pem /etc/ssl/beevision/cert.pem
sudo cp /etc/letsencrypt/live/beevision.yourdomain.gov.ng/privkey.pem   /etc/ssl/beevision/key.pem

# Option B: DSS internal CA (adjust paths to actual certificate locations)
sudo mkdir -p /etc/ssl/beevision
sudo cp /path/to/dss-issued/cert.pem /etc/ssl/beevision/cert.pem
sudo cp /path/to/dss-issued/key.pem  /etc/ssl/beevision/key.pem
sudo chmod 600 /etc/ssl/beevision/key.pem
```

---

## 5. First Deployment

```bash
cd /opt/beevision

# Start all services
make prod-up

# Wait for services to be healthy (30-60 seconds)
docker compose -f docker-compose.prod.yml ps

# Apply migrations
make prod-migrate

# Create the first superuser
make prod-createsuperuser

# Run smoke tests
make smoke-test

# Verify deployment
make deployment-status
```

Expected smoke test output:
```
BeeVision Smoke Tests — 2026-11-28T12:00:00Z
Target: https://beevision.yourdomain.gov.ng
-------------------------------------------
  ✓ GET /health/ → 200
  ✓ Health payload: status=ok
  ✓ GET /accounts/login/ → 200
  ✓ GET /static/css/main.css → 200
  ✓ /metrics blocked (status: 403)
  ✓ HTTP → HTTPS redirect: 301
  ✓ Database: healthy
  ✓ Cache: healthy
-------------------------------------------
Results: 8 passed, 0 failed
SMOKE TEST PASSED
```

---

## 6. Subsequent Deployments

```bash
cd /opt/beevision

# Pull latest code
git pull origin main

# Deploy (builds image, migrates, rolling restart, smoke test)
make deploy

# If smoke tests fail, the script auto-rolls back.
# To roll back manually:
make rollback
```

---

## 7. Zero-Downtime Deployment Pattern

The `deploy.sh` script restarts services in this order:

1. `celery_beat` — stops scheduling new tasks
2. `celery_worker` — drains queue then restarts
3. `daphne` — WebSocket server
4. `web` — Gunicorn (Nginx continues serving existing connections until Gunicorn's graceful timeout)
5. `nginx reload` — picks up any config changes

Nginx is never stopped — it proxies to the old `web` container until the new one is healthy. The 5-second pause between service restarts allows health checks to stabilize.

---

## 8. Post-Deployment Checklist

After every deployment:

- [ ] Smoke tests passed
- [ ] Grafana overview dashboard shows all services green
- [ ] No new CRITICAL alerts firing in Prometheus
- [ ] Login works end-to-end (test with a non-admin account)
- [ ] Camera health check task running (Celery beat active)
- [ ] Deployment recorded in `logs/deployments.log`

---

## 9. Scaling

| Component | How to scale |
|---|---|
| `web` (Gunicorn) | Increase `GUNICORN_WORKERS` or add more `web` replicas behind Nginx upstream |
| `celery_worker` | Increase `CELERY_CONCURRENCY` or add replicas (all share the same Redis queue) |
| `daphne` | Add replicas; Redis channel layer handles cross-process WebSocket routing |
| `db` | Add a streaming read replica; configure Django `DATABASES` with a router |
| `redis` | Redis Sentinel for HA; Redis Cluster for horizontal scale |
| `minio` | Add nodes to the erasure-coded cluster |

---

## 10. Troubleshooting

| Symptom | First check |
|---|---|
| `GET /health/` returns 503 | Check DB and Redis containers: `docker compose -f docker-compose.prod.yml logs db redis` |
| Migrations fail on deploy | Check `DB_USER` has DDL privileges; check disk space on DB volume |
| Static files 404 | Run `make prod-migrate` then `docker compose ... run --rm web python manage.py collectstatic` |
| Camera health checks not running | Check Celery beat: `docker compose ... logs celery_beat` — look for DatabaseScheduler errors |
| Evidence upload fails | Check MinIO health: `docker compose ... logs minio` and verify `MINIO_ACCESS_KEY`/`MINIO_SECRET_KEY` |
| SSL error | Verify cert paths in `.env` match actual file locations; check cert expiry: `openssl x509 -in /etc/ssl/beevision/cert.pem -noout -dates` |

---

## 11. Upgrading PostgreSQL or PostGIS

Never in-place upgrade PostgreSQL in production without a full backup and a tested restore. Use `pg_upgrade` or dump/restore. Contact Beesolvix before attempting.

---

## 12. Decommissioning a Camera Gateway

1. Set gateway status to `disabled` via the admin UI.
2. Wait for all queued sync events to drain (check `gateway_syncevent` table).
3. Revoke the gateway token: `make prod-migrate` and delete the gateway record.
4. Remove gateway network access from the firewall.
5. Document the decommission in the audit log.
