# Runbook: DiskSpaceCritical

**Alert:** `DiskSpaceCritical`
**Severity:** Critical
**Trigger:** Root filesystem < 10% free for 5 minutes
**Impact:** Database writes may fail. Evidence uploads will fail. Logs truncated.

---

## Immediate Actions (Do Before Investigating)

```bash
# 1. Find the largest disk consumers
du -sh /var/lib/docker/volumes/*/ 2>/dev/null | sort -hr | head -10
du -sh /opt/beevision/logs/
du -sh /opt/beevision/backups/

# 2. Check Docker image/volume overhead
docker system df
```

---

## Safe Quick Wins

```bash
# Remove unused Docker images (safe — does not affect running containers)
docker image prune -a --filter "until=24h"

# Remove stopped containers
docker container prune

# Compress old logs
find /opt/beevision/logs/ -name "*.log" -mtime +7 -exec gzip {} \;

# Remove old backup files (verify latest backup is intact first)
ls -lth /opt/beevision/backups/db/ | head -5
# Then delete old ones:
find /opt/beevision/backups/db/ -name "*.gz.enc" -mtime +14 -delete
```

---

## Health Check Log Growth

Camera health checks generate records at 60s intervals. Check the table size:

```bash
docker compose -f /opt/beevision/docker-compose.prod.yml exec db \
    psql -U ${DB_USER:-beevision} -c "
    SELECT pg_size_pretty(pg_total_relation_size('cameras_camerahealthcheck')) AS health_check_size;
    SELECT count(*) FROM cameras_camerahealthcheck;
    "
```

If health check records are very large, trigger the pruning task:

```bash
docker compose -f /opt/beevision/docker-compose.prod.yml exec celery_worker \
    celery -A beevision.config.celery call camera_connectors.prune_health_checks
```

---

## Permanent Fix

If disk usage consistently trends toward critical, the data volume needs to be expanded. Contact the DSS infrastructure team to provision additional storage before moving the volume.

---

## Never Delete

- `/var/lib/docker/volumes/beevision_postgres_data/` — primary database
- `/var/lib/docker/volumes/beevision_minio_data/` — evidence files
- `/opt/beevision/backups/db/daily_latest` (the most recent backup symlink)
