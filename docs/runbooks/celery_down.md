# Runbook: CeleryWorkerDown

**Alert:** `CeleryWorkerDown`
**Severity:** Critical
**Trigger:** `celery_workers_total < 1` for 2 minutes
**Impact:** No background processing. Camera health checks stop. Notifications not delivered. Analytics events not evaluated.

---

## Immediate Actions

```bash
# 1. Check Celery worker status
docker compose -f /opt/beevision/docker-compose.prod.yml ps celery_worker

# 2. Check logs
docker compose -f /opt/beevision/docker-compose.prod.yml logs --tail=50 celery_worker

# 3. Restart the worker
docker compose -f /opt/beevision/docker-compose.prod.yml up -d celery_worker

# 4. Verify worker registered
sleep 15
docker compose -f /opt/beevision/docker-compose.prod.yml exec celery_worker \
    celery -A beevision.config.celery inspect active
```

---

## Common Causes

| Cause | Signs in logs | Fix |
|---|---|---|
| DB connection error | `OperationalError: could not connect` | Check DB container is healthy |
| Redis connection error | `ConnectionError: Connection refused` | Check Redis container + `REDIS_URL` |
| Import error after bad deploy | `ModuleNotFoundError` | Roll back: `make rollback` |
| OOM kill | Exit code 137 | Increase `celery_worker` memory limit |
| Beat scheduler DB error | Beat logs: `ProgrammingError` | Run `make prod-migrate` to apply any pending migrations |

---

## Checking Queue Backlog

```bash
docker compose -f /opt/beevision/docker-compose.prod.yml exec redis \
    redis-cli -a "$REDIS_PASSWORD" llen celery
```

If the queue depth is very high (>1000), tasks may have accumulated during the outage. Workers will drain the queue on restart — monitor for a few minutes to ensure they are processing.

---

## Escalation

If workers do not start within 15 minutes of restart, escalate to the Beesolvix engineering team. Queue tasks may need to be purged if they are invalid after a failed migration.

```bash
# CAUTION: purges all pending tasks — only use as last resort
docker compose -f /opt/beevision/docker-compose.prod.yml exec celery_worker \
    celery -A beevision.config.celery purge
```
