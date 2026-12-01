# Runbook: PostgreSQLDown

**Alert:** `PostgreSQLDown`
**Severity:** Critical
**Trigger:** `up{job="postgresql"} == 0` for 1 minute
**Impact:** Complete platform failure. All reads and writes blocked.

---

## Immediate Actions

```bash
# 1. Check container status
docker compose -f /opt/beevision/docker-compose.prod.yml ps db

# 2. Check logs
docker compose -f /opt/beevision/docker-compose.prod.yml logs --tail=100 db

# 3. Check disk space (most common cause of PostgreSQL stopping)
df -h /var/lib/docker/volumes/

# 4. Try to restart
docker compose -f /opt/beevision/docker-compose.prod.yml up -d db
sleep 15
docker compose -f /opt/beevision/docker-compose.prod.yml exec db \
    pg_isready -U ${DB_USER:-beevision}
```

---

## Disk Full

If `df -h` shows the volume at 100%:

```bash
# Identify large files
du -sh /var/lib/docker/volumes/*/

# Check WAL archive size (can grow if archiving backs up)
docker compose -f /opt/beevision/docker-compose.prod.yml exec db \
    du -sh /var/lib/postgresql/wal_archive/

# Clean old WAL files (only after confirming recent backup exists)
docker compose -f /opt/beevision/docker-compose.prod.yml exec db \
    find /var/lib/postgresql/wal_archive/ -mtime +7 -delete
```

---

## Corruption Check

If PostgreSQL starts but reports errors:

```bash
docker compose -f /opt/beevision/docker-compose.prod.yml exec db \
    pg_dumpall -U postgres --globals-only > /dev/null 2>&1 && echo "Globals OK" || echo "CORRUPTION SUSPECTED"
```

If corruption is suspected:
1. **Stop all application services immediately.**
2. Contact Beesolvix engineering before attempting any repair.
3. Use the most recent verified backup for restore: `make restore BACKUP=<path>`

---

## Recovery from Backup

```bash
# Find most recent backup
ls -lt /opt/beevision/backups/db/ | head -5

# Restore (interactive — will prompt for confirmation)
make restore BACKUP=/opt/beevision/backups/db/beevision_YYYYMMDDTHHMMSSZ.sql.gz.enc

# After restore, run smoke tests
make smoke-test
```

**Expected RTO:** < 4 hours for a pilot-scale database with a recent backup.

---

## Escalation

Immediate escalation if:
- Database cannot start after 3 restart attempts
- Corruption is suspected
- The latest backup is more than 24 hours old
