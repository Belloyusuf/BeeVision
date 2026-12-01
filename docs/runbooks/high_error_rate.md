# Runbook: BeeVisionHighErrorRate

**Alert:** `BeeVisionHighErrorRate`
**Severity:** Warning
**Trigger:** >1% of requests returning 5xx over 5 minutes
**Impact:** Degraded operator experience. Some operations failing.

---

## Immediate Actions

```bash
# 1. Check which views/endpoints are failing
docker compose -f /opt/beevision/docker-compose.prod.yml logs web | \
    grep -E "ERROR|500" | tail -50

# 2. Check the top failing URLs
# In Grafana: BeeVision Overview → HTTP Request Rate by Status → filter status=5xx
# Or via logs:
docker compose -f /opt/beevision/docker-compose.prod.yml logs web | \
    grep " 500 " | awk '{print $7}' | sort | uniq -c | sort -nr | head -10

# 3. Check for database errors
docker compose -f /opt/beevision/docker-compose.prod.yml logs web | \
    grep -i "operationalerror\|programmingerror\|databaseerror" | tail -20

# 4. Check for missing migrations
docker compose -f /opt/beevision/docker-compose.prod.yml exec web \
    python manage.py showmigrations | grep "\[ \]"
```

---

## Common Causes

| Cause | Signs | Fix |
|---|---|---|
| Unapplied migration after deploy | `ProgrammingError: column does not exist` | `make prod-migrate` |
| DB connection pool exhausted | `OperationalError: too many connections` | Reduce `max_connections` consumers; restart web workers |
| Redis unavailable | `ConnectionError` in Celery tasks | Check Redis container |
| Template rendering error | `TemplateDoesNotExist` or `TemplateSyntaxError` | Roll back deployment |
| Uncaught exception in new code | Stack trace with new module path | Roll back: `make rollback` |
| MinIO unreachable during evidence ops | `ConnectionError` on evidence views | Check MinIO container |

---

## If a Recent Deployment Is the Cause

```bash
# Check deployment log
tail -5 /opt/beevision/logs/deployments.log

# Roll back
make rollback

# Confirm error rate drops in Grafana within 2 minutes
```
