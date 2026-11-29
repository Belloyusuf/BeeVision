# BeeVision — Security Architecture

**Version:** 0.1.0 (Pre-implementation)
**Status:** Stage 1 — Technical Foundation
**Date:** 2026-11-28
**Prepared by:** Beesolvix Consulting & Solutions

Security is a first-class design concern, not an afterthought. This document defines the threat model, security controls, audit triggers, and security engineering rules that govern every component of BeeVision.

---

## 1. Security Principles

1. **Least privilege.** Every user, service, and database role holds the minimum permissions required for its function. Permissions are granted explicitly; never assumed.
2. **Defense in depth.** No single control is relied upon exclusively. Network, application, and data-layer controls are layered.
3. **Secure by default.** New cameras, integrations, and features are disabled until explicitly authorized. No opt-out security.
4. **Fail closed.** When authorization checks fail, access is denied. No fallback to permissive mode.
5. **Auditability.** Every sensitive operation is logged with enough context to reconstruct what happened, who did it, and when.
6. **Separation of duties.** The officer who creates evidence cannot be the sole officer who exports it. Privileged operations require distinct actors.

---

## 2. Threat Model

### 2.1 Assets Under Protection

| Asset | Sensitivity |
|---|---|
| Live CCTV stream access | Critical — operational security |
| Recorded video and evidence | Critical — legal admissibility and privacy |
| Camera credentials | Critical — unauthorized access to physical infrastructure |
| Investigation case data and notes | High |
| Personal data in audit logs (IP, identity references) | High |
| System configuration and integration credentials | High |
| Gateway communication tokens | High |
| Analytics events | Medium |
| Camera metadata and health data | Medium |

### 2.2 Threat Actors

| Actor | Description | Likely Attack Vector |
|---|---|---|
| External attacker | No authorized access; opportunistic or targeted | Network perimeter, exposed services, phishing |
| Insider — unauthorized access | Legitimate user accessing data outside their scope | Horizontal privilege escalation, shared credentials |
| Insider — malicious | Authorized user with intent to exfiltrate or tamper | Evidence tampering, unauthorized export, log deletion |
| Compromised service account | Service credential stolen | Lateral movement, bulk data access |
| Compromised gateway | Gateway node physically or logically compromised | MITM on camera streams, false event injection |
| Supply chain | Compromised dependency or container image | Code execution, credential exfiltration |

### 2.3 Threat Scenarios

| ID | Scenario | Impact |
|---|---|---|
| T-01 | Operator views cameras outside their organization scope | Privacy violation, unauthorized surveillance |
| T-02 | Investigator accesses case evidence beyond assigned scope | Breach of investigation integrity |
| T-03 | Evidence file tampered with before export | Legal admissibility compromised |
| T-04 | Camera credentials exposed in logs or API responses | Physical camera access by unauthorized party |
| T-05 | Audit log records deleted or modified | Loss of accountability; forensic evidence destroyed |
| T-06 | Gateway authentication token stolen; false events injected | Fabricated analytics events in investigations |
| T-07 | Brute force on operator login | Account takeover |
| T-08 | RTSP stream accessed without platform authorization | Unauthorized surveillance |
| T-09 | Sensitive admin API endpoint exposed without auth | Full platform compromise |
| T-10 | AI event used without human review to justify an action | Due process violation |
| T-11 | Insecure direct object reference on evidence/case API | Horizontal access to others' cases |
| T-12 | Unencrypted communication between gateway and central | Stream interception |

---

## 3. Network Security

### 3.1 Perimeter

```
Internet
   │  (HTTPS/TLS 1.2+ only)
   ▼
 Nginx (reverse proxy, TLS termination)
   │
   ├── /         ──► Django Web App (Gunicorn, internal only)
   ├── /api/     ──► Django REST API (Gunicorn)
   ├── /ws/      ──► Django Channels (Daphne/ASGI)
   └── /streams/ ──► Video Service (stream endpoint, token-validated)

Internal services (Docker network, not externally exposed):
  Django ◄──► Redis
  Django ◄──► PostgreSQL
  Django ◄──► Video Service (REST)
  Django ◄──► AI Service (REST)
  Django ◄──► MinIO (S3)
  Celery workers ◄──► Redis
  Prometheus ◄──► all services (metrics scrape, internal only)
```

**Rules:**
- PostgreSQL, Redis, MinIO, Celery, Prometheus are never exposed outside the Docker network.
- Nginx enforces HTTPS; HTTP redirects to HTTPS; HSTS header set.
- TLS certificate management: Let's Encrypt for internet-facing; internal CA for service-to-service (TBD-Q: DSS PKI).
- Only ports 80 (redirect) and 443 exposed on the host.

### 3.2 Gateway-to-Central Communication

- All gateway communication over TLS 1.2+ on a dedicated VPN or restricted network path.
- Each gateway authenticates with a unique, rotating API token.
- Tokens stored as bcrypt hashes server-side; plaintext only at gateway provisioning time.
- Gateway tokens have a scope: they can only push health/events, never pull sensitive data.
- If a gateway token is compromised, its revocation invalidates all associated sessions without system-wide impact.

### 3.3 Camera-to-Platform Communication

- RTSP streams from cameras travel to the Video Service, not to Django.
- RTSP over RTSPS (TLS) where supported by device.
- Camera credentials never leave the Video Service except through the permissioned credential API.
- IP ranges for authorized cameras are defined per gateway; connections from outside approved ranges are logged and blocked.

---

## 4. Authentication

### 4.1 Operator Authentication

| Control | Implementation |
|---|---|
| Password hashing | Django default: PBKDF2-SHA256 (upgrade to Argon2 in production) |
| Password policy | Min 12 chars, complexity, dict check, no last-10 reuse |
| MFA (TOTP) | Mandatory for all privileged roles (System Admin, Security Admin, Ops Supervisor, Investigator, Evidence Officer) |
| Session management | Server-side sessions in Redis; not cookie-stored JWTs |
| Session expiry | Configurable inactivity timeout (default 30 min) + absolute (default 12 h) |
| Brute force | Lock account after 5 failures; exponential backoff per IP; Celery-based unlock |
| Secure cookies | `HttpOnly`, `Secure`, `SameSite=Lax`; no JavaScript access to session tokens |
| CSRF protection | Django middleware enabled; not disabled for any view |

### 4.2 Service-to-Service Authentication

- Internal APIs (video service, AI service) authenticated with rotating API tokens scoped to the specific service.
- Tokens stored in environment config; never hardcoded; rotated on deployment.
- Short TTL tokens for stream authorization (default 15 min, configurable).

### 4.3 Gateway Authentication

- Unique token per gateway; bcrypt-hashed in DB.
- Token rotation policy: TBD-Q (minimum: on decommission, on suspected compromise).
- Gateway requests validated against: token, gateway ID, expected source IP range.

---

## 5. Authorization

### 5.1 RBAC Model

Roles and their primary boundaries:

| Role | Scope | Cannot |
|---|---|---|
| System Administrator | Full platform management | Cannot delete audit records; subject to own audit |
| Security Administrator | User/role/permission management, security config | Cannot access case evidence directly |
| Operations Supervisor | Incidents, assignments, escalation, camera view | Cannot manage users/roles |
| Control Room Operator | Live cameras, incident logging, assigned to their org | Cannot access unassigned incidents, cannot export |
| Investigator | Assigned cases only; camera scope per case | Cannot access cameras outside case scope |
| Evidence Officer | Evidence upload/verify/custody in assigned cases | Cannot create or close cases |
| Technical Engineer | Camera registration, gateway config, stream management | Cannot access case data |
| Auditor | Read audit logs, compliance reports | Read-only; no operational actions |

### 5.2 Object-Level Permissions

Django object-level permissions are applied for:
- **Camera access**: user's organization must own or be explicitly authorized for the camera.
- **Case access**: only assigned investigators and supervisor(s) of the case's organization.
- **Evidence access**: only within assigned case; Evidence Officer for custody actions.
- **Stream access**: requires `view_stream` permission AND camera is in `authorized`/`connected` state AND user's org is authorized.

Rule: permission checks happen in the **service layer**, not only in views. Views delegate to service functions; service functions enforce authorization. This prevents logic-bypass via direct API calls.

### 5.3 Insecure Direct Object Reference Prevention

- All API identifiers use UUIDs (non-sequential, non-guessable).
- Every API endpoint performs ownership/scope checks before returning any object.
- No endpoint returns a list of IDs without scope filtering.

---

## 6. Data Security

### 6.1 Encryption at Rest

| Data | Encryption |
|---|---|
| PostgreSQL data directory | OS/disk-level encryption (dm-crypt/LUKS on Linux hosts) — TBD-Q: DSS server provisioning |
| Evidence files and video clips | Server-side encryption in MinIO (AES-256) |
| Camera credentials | Column-level Fernet encryption; key stored in env/KMS, not in DB |
| MFA seeds | Column-level encryption |
| Audit records | Protected by DB controls (not encrypted, but access-restricted) |

### 6.2 Encryption in Transit

- All external traffic: TLS 1.2+ minimum; TLS 1.3 preferred.
- Internal services: private Docker network; TLS between gateway and central; TLS for MinIO access.
- RTSP over TLS (RTSPS) where camera supports it.

### 6.3 Credential Management

- **Never hardcode** credentials, API keys, or secrets in source code, templates, comments, or Docker files.
- All secrets in environment variables loaded from `.env` (dev) or a secrets manager (production — TBD-Q: HashiCorp Vault or AWS Secrets Manager).
- `.env` files are in `.gitignore`; only `.env.example` with placeholder values is committed.
- Encryption keys are separate from the database and application.
- Credential rotation does not require application redeployment.

### 6.4 Evidence Integrity

- SHA-256 hash computed server-side at upload; stored in DB.
- Hash re-verified on every evidence access; mismatch triggers an alert and blocks delivery.
- Evidence export is watermarked where technically feasible (embedded metadata).
- Export logs include: exporter, timestamp, purpose, hash of exported file.

---

## 7. Application Security

### 7.1 Django Security Configuration

The following Django settings are enforced in production:

```python
# settings/production.py
DEBUG = False
ALLOWED_HOSTS = [...]  # Explicit; never ['*']

# Session
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SESSION_ENGINE = 'django.contrib.sessions.backends.cache'  # Redis

# CSRF
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True

# Security headers (via SecurityMiddleware)
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_SSL_REDIRECT = True
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 12}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]
```

### 7.2 Input Validation

- All API inputs validated through DRF serializers; no raw request.data access in business logic.
- File uploads validated for content type (not just extension), size limits, and virus-scan hook (TBD-Q: ClamAV integration).
- Parameterized queries via Django ORM; raw SQL only where unavoidable, using `params=` argument.
- No `eval()`, `exec()`, `shell=True` in subprocess calls.

### 7.3 Output Security

- Templates use Django's auto-escaping; `mark_safe` and `| safe` are forbidden except in documented, reviewed exceptions.
- API responses never include: camera credential plaintext, user password hashes, encryption keys, internal stack traces.
- Error responses in production return generic messages; detail logged server-side only.

### 7.4 Rate Limiting and Throttling

- Login endpoint: 5 attempts per 5 min per account; 20 per hour per IP — via `django-ratelimit` or DRF throttle.
- API endpoints: per-role throttle classes (Operator: 300/min, Auditor: 60/min, Service account: configurable).
- Stream token requests: 10/min per user.

### 7.5 Dependency Management

- Dependencies pinned to exact versions in `requirements/`.
- `pip-audit` or `safety check` runs in CI pipeline on every build.
- Base Docker images pinned to specific digest hashes; not `:latest`.
- `dependabot` or equivalent automated PR for security patches.

---

## 8. Audit Triggers

The following operations write to `audit_records` with actor, timestamp, object, and detail:

**Authentication:**
- `login_success`, `login_failure`, `logout`, `mfa_enabled`, `mfa_disabled`, `password_changed`, `account_locked`, `account_unlocked`

**User & role management:**
- `user_created`, `user_modified`, `user_deactivated`, `role_assigned`, `permission_granted`, `permission_revoked`

**Camera operations:**
- `camera_registered`, `camera_authorized`, `camera_disabled`, `camera_credentials_accessed`, `camera_credentials_changed`, `camera_status_changed`

**Video:**
- `stream_session_started`, `stream_session_ended`, `recording_accessed`, `recording_exported`

**Analytics:**
- `analytics_model_deployed`, `analytics_config_assigned`, `analytics_event_reviewed`

**Incidents & investigations:**
- `incident_created`, `incident_assigned`, `incident_escalated`, `incident_resolved`, `case_created`, `case_opened`, `case_closed`, `case_camera_added`, `case_camera_removed`

**Evidence:**
- `evidence_uploaded`, `evidence_accessed`, `evidence_exported`, `evidence_transferred`, `evidence_integrity_failed`, `evidence_deleted_request`, `evidence_deleted_approved`

**Administration:**
- `gateway_registered`, `gateway_token_rotated`, `integration_enabled`, `integration_disabled`, `system_config_changed`, `audit_log_exported`

---

## 9. Infrastructure Security

### 9.1 Docker and Container Security

- Containers run as non-root users.
- Read-only container filesystems where possible.
- No privileged containers.
- Secrets injected via environment, not baked into images.
- Docker socket not mounted into application containers.
- Base images scanned for CVEs in CI.

### 9.2 Database Security

- PostgreSQL not exposed outside Docker network.
- Dedicated least-privilege DB user per service:
  - `beevision_app` — CRUD on application tables (no access to `audit_records` for UPDATE/DELETE)
  - `beevision_migrations` — DDL rights, used only during deployment
  - `beevision_readonly` — SELECT only, used by reporting/audit queries
- `audit_records` table: `REVOKE UPDATE, DELETE ON audit_records FROM beevision_app;` applied post-migration.
- Database backups encrypted; backup files stored with the same access controls as evidence.
- WAL archiving enabled; point-in-time recovery tested before production.

### 9.3 Secrets in CI/CD

- CI/CD pipelines receive secrets as masked environment variables, never in source.
- Deployment keys rotated per environment.
- Staging and production environments are completely separate.

---

## 10. Privacy Controls

| Control | Implementation |
|---|---|
| Data minimization | No personal data in development fixtures; synthetic data only |
| Camera sightings ≠ GPS location | Schema enforces this: `camera_sightings.coordinates` is the camera location, not a person's |
| PII in audit logs | Strip credential/biometric fields before logging; use object IDs only |
| Evidence retention | Configurable per-class policy; deletion requires dual authorization |
| Right to delete | Documented workflow; not automated without legal authorization |
| Biometric module isolation | Separate DB, separate authorization chain, human review mandatory |
| Access logs | Available to Auditor for FOIA/policy compliance review |

---

## 11. Security Testing Requirements

Before pilot deployment:

| Test | Who | When |
|---|---|---|
| Automated SAST (bandit, semgrep) | CI pipeline | Every commit |
| Dependency vulnerability scan (pip-audit) | CI pipeline | Every build |
| DAST (OWASP ZAP baseline scan) | Dev team | Pre-deployment |
| Penetration test | Authorized external professionals | Before pilot |
| Auth and privilege escalation test | Dev team | Before Stage 3 completion |
| Evidence integrity test | Dev team | Before Stage 6 completion |
| Audit log tamper-resistance test | Dev team | Before Stage 6 completion |

Security test results are documented. Findings are assigned severity and tracked to resolution before deployment.

---

## 12. Incident Response (Platform Security Events)

If a platform security event occurs:

1. Detect: Prometheus alert or audit log anomaly triggers Security Administrator notification.
2. Contain: Affected user accounts suspended; compromised gateway tokens revoked immediately.
3. Assess: Audit log exported (hash-verified) and preserved as evidence.
4. Notify: DSS technical team notified per agreed protocol (TBD-Q).
5. Remediate: Root cause identified; patch applied; regression test written.
6. Review: Post-incident review document produced within 72 hours.

---

## 13. What BeeVision Will Never Do

These are hard engineering constraints, not aspirational guidelines:

- **Never store camera credentials in plaintext** — in DB, logs, API responses, or config files.
- **Never expose CCTV streams to the public internet** — streams require authenticated, scoped, time-limited tokens.
- **Never use real government footage or personal data as development test data** — synthetic data only.
- **Never allow an AI-generated event to trigger an automated enforcement action** — human review is mandatory.
- **Never scan the internet for cameras** — discovery is through approved inventories and authorized network ranges only.
- **Never bypass authorization to simplify an integration** — if an integration requires disabling auth, the integration is not authorized.
- **Never run biometric identification without independent legal authorization, human review, and a separate restricted module** — not in this codebase without that clearance.
