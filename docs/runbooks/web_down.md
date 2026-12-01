# Runbook: BeeVisionWebDown

**Alert:** `BeeVisionWebDown`
**Severity:** Critical
**Trigger:** `up{job="beevision_django"} == 0` for 1 minute
**Impact:** All operators locked out. No live view, no incident logging, no evidence access.

---

## Immediate Actions (< 5 minutes)

```bash
# 1. Check container status
docker compose -f /opt/beevision/docker-compose.prod.yml ps

# 2. Check web service logs (last 50 lines)
docker compose -f /opt/beevision/docker-compose.prod.yml logs --tail=50 web

# 3. Check if the health endpoint responds internally
docker compose -f /opt/beevision/docker-compose.prod.yml \
    exec web curl -sf http://localhost:8000/health/ || echo "UNREACHABLE"
```

---

## Decision Tree

```
Is the web container running?
├── NO  → Go to §A (Container not running)
└── YES → Is health endpoint responding?
          ├── NO  → Go to §B (Container running but unhealthy)
          └── YES → Is Nginx up? → Go to §C (Nginx issue)
```

---

## §A — Container Not Running

```bash
# Check exit code and reason
docker compose -f /opt/beevision/docker-compose.prod.yml ps --format json | \
    python3 -c "import json,sys; [print(s['Name'], s['State'], s.get('Status','')) for s in json.load(sys.stdin)]"

# Check if it crashed (OOM, startup failure)
docker compose -f /opt/beevision/docker-compose.prod.yml logs web | tail -100

# Restart the web service
docker compose -f /opt/beevision/docker-compose.prod.yml up -d web

# Wait 20 seconds and check health
sleep 20 && make smoke-test
```

**Common causes:**
- OOM kill: increase `memory` limits in `docker-compose.prod.yml`
- Migration failure at startup: check `DB_PASSWORD` and DB connectivity
- Python import error after a bad deployment: roll back with `make rollback`

---

## §B — Container Running but Unhealthy

```bash
# Check detailed health
docker compose -f /opt/beevision/docker-compose.prod.yml exec web \
    curl -s http://localhost:8000/health/ | python3 -m json.tool

# Check if DB is reachable from web container
docker compose -f /opt/beevision/docker-compose.prod.yml exec web \
    python manage.py dbshell -- -c "SELECT 1;"

# Check if Redis is reachable
docker compose -f /opt/beevision/docker-compose.prod.yml exec web \
    python -c "from django.core.cache import cache; cache.set('ping','pong'); print(cache.get('ping'))"
```

---

## §C — Nginx Issue

```bash
# Check Nginx logs
docker compose -f /opt/beevision/docker-compose.prod.yml logs nginx | tail -50

# Test Nginx config
docker compose -f /opt/beevision/docker-compose.prod.yml exec nginx nginx -t

# Reload Nginx
docker compose -f /opt/beevision/docker-compose.prod.yml exec nginx nginx -s reload
```

---

## Escalation

If the service is not restored within 30 minutes:
1. Notify the Operations Supervisor.
2. Check whether a recent deployment caused the failure — if so, run `make rollback`.
3. Contact Beesolvix on-call engineering if the issue persists.

---

## Post-Incident

After service is restored:
1. Run `make smoke-test` and confirm all 8 checks pass.
2. Write an incident post-mortem note within 72 hours.
3. Update `logs/deployments.log` with the incident timestamp and resolution.
