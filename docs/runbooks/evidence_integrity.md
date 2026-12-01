# Runbook: Evidence Integrity Failure

**Alert:** `EvidenceIntegrityFailure`
**Severity:** Critical
**Trigger:** Evidence-related 500 errors detected
**Impact:** Evidence access blocked. Chain-of-custody integrity at risk. Legal admissibility implications.

---

## This Is a Zero-Tolerance Alert

An evidence integrity failure means the SHA-256 hash of a stored file does not match the hash recorded at upload time. This can indicate:

1. Storage corruption (most common — hardware/software fault)
2. Unauthorized file modification (security incident)
3. Bug in the storage layer (software fault)

**Stop and assess before taking any action.** Do not attempt to "fix" a hash mismatch by overwriting the hash record. The hash record is the ground truth.

---

## Immediate Actions

```bash
# 1. Identify which evidence item triggered the error
docker compose -f /opt/beevision/docker-compose.prod.yml logs web | \
    grep -i "evidence integrity" | tail -20

# 2. Check the audit log for the item
docker compose -f /opt/beevision/docker-compose.prod.yml exec web \
    python manage.py shell -c "
from beevision.apps.audit_logs.models import AuditRecord
records = AuditRecord.objects.filter(action='evidence_integrity_failed').order_by('-occurred_at')[:5]
for r in records:
    print(r.occurred_at, r.object_repr, r.detail)
"
```

---

## Assessment Checklist

- [ ] Is this a single item or multiple items?
- [ ] When was the item last successfully accessed?
- [ ] Has MinIO reported any errors in the last 24h?
- [ ] Is there a MinIO disk I/O error in the system logs?
- [ ] Was there a hardware event (disk replacement, power failure) around the time of the failure?
- [ ] Was the item accessed by an unusual user account?

---

## If Storage Corruption (Hardware/Software Fault)

```bash
# Check MinIO health
docker compose -f /opt/beevision/docker-compose.prod.yml logs minio | \
    grep -iE "error|corruption|bitrot" | tail -20

# If MinIO is running with erasure coding, check healing status
docker compose -f /opt/beevision/docker-compose.prod.yml exec minio \
    mc admin heal local --recursive
```

If the file is genuinely corrupted and unrecoverable, document this in the evidence custody record and notify the case officer and Security Administrator.

---

## If Unauthorized Modification (Security Incident)

**Escalate immediately** to the Security Administrator and DSS security team. Do not:
- Modify any files or records
- Restart services
- Delete logs

Preserve the full audit trail:
```bash
# Export audit records for the affected evidence item
docker compose -f /opt/beevision/docker-compose.prod.yml exec web \
    python manage.py shell -c "
import csv, sys
from beevision.apps.audit_logs.models import AuditRecord
qs = AuditRecord.objects.filter(object_type='evidence', object_repr='<EVIDENCE_CODE>').order_by('occurred_at')
writer = csv.writer(sys.stdout)
writer.writerow(['occurred_at','action','actor','detail'])
for r in qs:
    writer.writerow([r.occurred_at, r.action, r.actor_username, r.detail])
"
```

This is a potential criminal investigation — treat all system evidence with chain-of-custody discipline.

---

## Recovery

If a good backup copy of the evidence file exists:
1. Obtain approval from the Evidence Officer and a supervisor.
2. Upload the backup copy as a **new evidence version** (do not overwrite).
3. Document the original integrity failure and the recovery action in the custody record.
4. Flag the case officer and legal team.

**Never silently replace a failed evidence item without documentation.**
