# BeeVision — Development Roadmap

**Version:** 0.1.0 (Pre-implementation)
**Status:** Stage 1 — Technical Foundation
**Date:** 2026-11-28
**Prepared by:** Beesolvix Consulting & Solutions

This roadmap is a phased engineering plan, not a project management schedule. Durations are engineering estimates in developer-weeks; they assume a small focused team (2–3 engineers) and do not account for stakeholder review cycles, procurement delays, DSS authorization processes, or infrastructure provisioning time. Every estimate must be re-evaluated before each milestone begins.

No milestone begins until its preceding milestone's acceptance criteria are met. No milestone is "done" until it is tested and documented.

---

## Roadmap Overview

```
Stage 1 ──► Stage 2 ──► Stage 3 ──► Stage 4 ──► Stage 5 ──► Stage 6 ──► Stage 7 ──► Stage 8
Foundation   Setup      Core Mgmt   Video       AI          Incidents/   Deploy/     Pilot
(now)        2–3 wks    4–6 wks     4–5 wks     3–4 wks     Evidence     Security    Validation
                                                             4–5 wks      3–4 wks     ongoing
```

Total estimated engineering effort to pilot-ready: **20–27 developer-weeks** (excluding Stage 1 and procurement/authorization dependencies).

---

## Stage 1 — Technical Foundation (Current)

**Goal:** Produce a complete, reviewed technical foundation before a single line of application code is written.

**Deliverables:**
- [x] PROJECT_OVERVIEW.md
- [x] SYSTEM_ARCHITECTURE.md
- [x] SOFTWARE_REQUIREMENTS_SPECIFICATION.md
- [x] DATABASE_DESIGN.md
- [x] SECURITY_ARCHITECTURE.md
- [x] INFRASTRUCTURE_REQUIREMENTS.md
- [x] DEVELOPMENT_ROADMAP.md
- [x] OPEN_QUESTIONS.md
- [x] CHANGELOG.md

**Gate:** Beesolvix founder and DSS technical lead review and approve the foundation documents. Open questions in `OPEN_QUESTIONS.md` are triaged — some resolved, the rest assigned owners and tracked.

---

## Stage 2 — Project Foundation

**Goal:** A running, containerized project skeleton that every developer can spin up with one command. No application features yet — only infrastructure wiring.

**Estimated effort:** 2–3 developer-weeks

### Milestones

#### 2.1 — Project scaffolding
- Django project created under `beevision/`
- Settings split: `base.py`, `development.py`, `production.py`, `test.py`
- Environment config via `python-decouple` or `django-environ`; `.env.example` committed
- All 18 app directories created with empty `apps.py`, `models.py`, `urls.py`
- `requirements/base.txt`, `development.txt`, `production.txt`, `test.txt` defined with pinned versions
- `ruff` linting and `mypy` (lenient) configured; both pass on empty project

#### 2.2 — Docker Compose environment
- `docker/` directory with Dockerfile for the Django app
- `docker-compose.yml` orchestrates: PostgreSQL+PostGIS, Redis, Django (dev server), Celery worker, Celery beat, Nginx, MinIO
- `docker-compose.override.yml` for developer-specific overrides (not committed)
- Health checks defined for every service
- `Makefile` or `scripts/dev.sh` with: `up`, `down`, `migrate`, `test`, `shell`, `logs`

#### 2.3 — Base Django wiring
- PostGIS extension enabled in a base migration
- Custom `User` model defined in `accounts` (UUID PK, extends AbstractUser)
- Django admin enabled and restricted to `is_staff` only
- Static files configured; Tailwind CSS build pipeline set up (PostCSS + `django-tailwind` or manual)
- Base HTML template: `templates/base/base.html`, `base/nav.html`, `base/footer.html`
- Health check endpoint: `GET /health/` returns `{"status": "ok"}` with 200

#### 2.4 — Async infrastructure
- Celery configured with Redis broker and Redis result backend
- Beat scheduler configured for periodic tasks
- Sample task verified end-to-end: task queued from Django shell → executed by worker → result confirmed

#### 2.5 — Logging and observability
- Structured JSON logging configured (`python-json-logger`)
- Log levels configurable via environment
- Request logging middleware (method, path, status, duration, request_id)
- Prometheus metrics endpoint via `django-prometheus`: `GET /metrics/`
- Sentry integration optional (DSN from environment; disabled if not set)

#### 2.6 — Test infrastructure
- `pytest` + `pytest-django` configured
- Factories via `factory_boy`
- `conftest.py` with shared fixtures: `api_client`, `user_factory`, `admin_client`
- Smoke test: settings load, DB connection, Redis connection, Celery ping, health endpoint

**Stage 2 Acceptance Criteria:**
1. `docker compose up` starts all services with no errors
2. `GET /health/` returns 200
3. `GET /metrics/` returns Prometheus text format
4. `python manage.py migrate` completes cleanly; PostGIS extension confirmed
5. Sample Celery task executes through Redis; result confirmed
6. `pytest` passes; `ruff` passes; `mypy` passes (lenient)
7. No secrets committed; `.env.example` documents every variable
8. Tailwind CSS compiles; base template renders in browser

---

## Stage 3 — Core Management System

**Goal:** A usable, secure management system for users, organizations, cameras, gateways, and audit logs. This is the operational backbone everything else builds on.

**Estimated effort:** 4–6 developer-weeks

**Prerequisite:** Stage 2 accepted. At least the following Open Questions resolved: Q1, Q2, Q3, Q4, Q6.

### Milestones

#### 3.1 — Authentication system (accounts)
- Login / logout with CSRF protection
- Password policy enforcement (custom validators)
- TOTP MFA via `django-otp` (setup, verify, backup codes)
- MFA mandatory for privileged roles (enforced at login middleware)
- Account lockout after 5 failures; Celery-scheduled unlock
- Login throttle per account + per IP
- Session management: Redis-backed, inactivity + absolute timeout
- Password change, password reset (email-based token)
- Security headers middleware configured

#### 3.2 — RBAC (accounts + permissions)
- 8 roles seeded via data migration
- Granular permissions seeded and assigned to roles
- `RoleRequiredMixin` and `permission_required` decorator for views
- Object-level permission checks in service layer (not views)
- Role assignment via admin; audit-logged

#### 3.3 — Organizations (organizations)
- CRUD for organizations with hierarchy (parent_id self-FK)
- Organization scoping applied to all subsequent modules
- Admin interface for organization management (System Administrator only)

#### 3.4 — Locations (locations)
- Location model with PostGIS geometry
- Hierarchy: country → region → state → site
- Admin map interface for adding coordinates (Leaflet.js in admin, PostGIS backend)
- API endpoint for map overlay queries

#### 3.5 — Camera inventory (cameras)
- Camera registration form
- Camera state machine enforced in service layer
- Encrypted credential storage (Fernet; key from environment)
- Camera credential access permissioned separately; audit-logged
- Camera authorization workflow: submit → approve/reject
- Camera list view: filterable by status, location, gateway, organization
- Camera detail view: metadata, health history, stream sessions

#### 3.6 — Gateway management (gateways)
- Gateway registration with token issuance
- Heartbeat API endpoint (authenticated by gateway token)
- Gateway status view; last heartbeat display
- Gateway-camera assignment

#### 3.7 — Audit log (audit_logs)
- `AuditRecord` model with write-only application DB role
- `audit_log()` service function; decorators for common patterns
- Middleware to capture `request_id` for correlating request-scoped events
- Audit log viewer for Auditor role (search by actor, action, object, date range)
- Audit log export (CSV) for Auditor role; export itself audit-logged

#### 3.8 — Dashboard skeleton (dashboard)
- Role-specific home page routing
- Summary widgets: camera count by status, active alerts, recent incidents
- Real-time camera status updates via HTMX polling (not WebSocket yet)

**Stage 3 Acceptance Criteria:**
1. Login/logout work; MFA enforced for privileged roles
2. Account lockout triggers correctly; unlocks after configured period
3. All 8 roles exist; permission boundaries verified by test cases
4. Camera registered → state machine transitions verified by unit tests
5. Camera credential never appears in API response, logs, or template output
6. Audit records written for: login, camera access, credential access, role change
7. Audit records cannot be updated or deleted via any application code path (DB test)
8. All new views have permission tests: unauthenticated → 302, wrong role → 403

---

## Stage 4 — Video Infrastructure

**Goal:** Authorized operators can view live streams from connected cameras. Stream health is monitored automatically.

**Estimated effort:** 4–5 developer-weeks

**Prerequisite:** Stage 3 accepted. Test cameras or mock RTSP streams available. At least Open Questions Q7, Q8, Q9 resolved.

### Milestones

#### 4.1 — Camera connector framework (camera_connectors)
- `AbstractCameraConnector` interface defined
- `MockCameraConnector` using synthetic RTSP streams (for development; clearly labeled)
- `RTSPConnector` implementation
- `ONVIFConnector` implementation (Profile T: device discovery, stream URI, PTZ if available)
- Connector factory: selects implementation based on camera protocol field
- Connection test: returns success/failure + latency without storing credentials in logs

#### 4.2 — Video Service integration (video_ingestion)
- `VideoServiceClient` interface (HTTP client wrapping internal Video Service API)
- `MockVideoServiceClient` for development (returns fake stream tokens)
- Stream session lifecycle: request → starting → active → ended/failed
- Token-gated HLS endpoint integration
- Stream session logged to `stream_sessions` table

#### 4.3 — Stream profiles (video_management)
- Stream profile CRUD (Technical Engineer)
- Profile assignment to cameras
- Sub-stream selection based on operator context (live view vs analytics)

#### 4.4 — Live view UI (video_management)
- Camera player component (HLS.js; no external CDN)
- Configurable multi-camera layouts (1/4/9/16 cameras per wall)
- Camera group management
- Layout persistence per user
- Stream reconnect with exponential backoff (client-side HLS.js config)

#### 4.5 — Stream health monitoring
- Celery periodic task: health check each connected camera every 60s
- Health metrics written to `camera_health_checks`
- Status transition triggers: connected → offline, offline → connected
- Offline → notification dispatch
- Stream freeze detection via Video Service event
- Health dashboard widget with per-camera sparklines

#### 4.6 — Recording metadata
- `Recording` records created by Video Service event callbacks
- Time-based footage search: camera + date/time window → available segments list
- Playback link generation (token-gated, audit-logged)

**Stage 4 Acceptance Criteria:**
1. Mock RTSP stream plays end-to-end in the live view UI
2. Camera status transitions correctly on connection/disconnection
3. Health checks run on schedule; offline camera triggers notification event
4. Stream session is audit-logged (start, end, user, camera)
5. Stream token expires; expired token cannot replay the stream
6. Layout saves and restores correctly per user
7. No RTSP credentials appear in browser network traffic or Django logs

---

## Stage 5 — AI Analytics

**Goal:** Modular, versioned AI analytics running against selected camera streams, producing reviewable events.

**Estimated effort:** 3–4 developer-weeks

**Prerequisite:** Stage 4 accepted. AI service infrastructure available (CPU minimum; GPU for performance). Open Questions Q11, Q12 resolved.

### Milestones

#### 5.1 — AI Service framework
- `AbstractAnalyticsModel` interface
- Model registry in `analytics_models` table
- `MockAnalyticsModel` generating synthetic events (clearly labeled)
- Initial implementations: motion detection, person detection, vehicle detection
- Confidence threshold configuration per deployment

#### 5.2 — Analytics configuration
- Per-camera analytics configuration assignment
- Zone and line configuration (polygon/polyline in JSONB)
- Enable/disable per camera without service restart
- Configuration version history

#### 5.3 — Event pipeline
- AI Service posts events to internal Django API (service-token authenticated)
- `analytics_events` stored with model version, confidence, payload
- Keyframe stored to MinIO; reference in event record
- Celery worker: evaluate notification rules against new events

#### 5.4 — Event review UI
- Pending events queue for Control Room Operator / Operations Supervisor
- Event detail: camera, timestamp, type, confidence, keyframe image, bounding boxes
- Actions: Confirm, Dismiss, Escalate to incident
- Review recorded in `analytics_events.review_status`; audit-logged

#### 5.5 — Model monitoring
- Event volume per model per day
- Confidence distribution histogram
- Review outcome rates (confirmed / dismissed ratio)
- Grafana dashboard for AI analytics health

**Stage 5 Acceptance Criteria:**
1. Mock analytics model generates events on schedule
2. Events stored with correct model_id, model_version, confidence
3. Event review (confirm/dismiss) updates status and writes audit record
4. No event triggers any automated action — all events require human review
5. Model can be disabled without code change; configuration change only
6. Confidence threshold can be changed without redeployment

---

## Stage 6 — Incidents, Investigations, Evidence, Maps, Notifications

**Goal:** Complete the operational and investigative workflow. Officers can log incidents, investigators can open cases, evidence can be managed with chain-of-custody.

**Estimated effort:** 4–5 developer-weeks

**Prerequisite:** Stage 5 accepted. Open Questions Q5, Q10, Q13, Q14 resolved.

### Milestones

#### 6.1 — Incidents (incidents)
- Incident creation (manual and from AI event escalation)
- Status workflow with transitions and transition guards
- Assignment, escalation, resolution forms
- Incident notes (append-only)
- Incident activity log (append-only)
- Camera and recording linking to incident

#### 6.2 — Investigations (investigations)
- Case creation with auto-generated reference number
- Investigator assignment with scoped access
- Camera scope and time-window selection
- Footage retrieval request workflow
- Event correlation view (AI events + incidents in case scope + time window)
- Case notes and approval workflow

#### 6.3 — Evidence (evidence)
- Secure upload: file → MinIO (SSE) → SHA-256 hash → `evidence_items` record
- Hash verification on every access; mismatch alert
- Custody record chain (append-only)
- Evidence export: permission check → reason capture → watermark → export log
- Retention policy enforcement via Celery scheduled job
- Evidence deletion workflow (dual authorization)

#### 6.4 — Geographic mapping (maps)
- Leaflet.js map view using PostGIS spatial queries
- Camera overlay: location, ID, status colour
- Gateway overlay
- Incident location pins with time filter
- Camera sightings layer: "observed at camera X, time T" — no personal location inference

#### 6.5 — Notifications (notifications)
- Notification rule engine: event type + condition JSONB → routing
- In-app notifications via Django Channels WebSocket push
- Email notification via configured SMTP
- Delivery tracking and retry (Celery)
- Per-user notification preferences

**Stage 6 Acceptance Criteria:**
1. Incident created from AI event escalation; camera linked automatically
2. Case created; investigator can only access cameras in case scope
3. Evidence upload: SHA-256 computed server-side; hash stored; verified on download
4. Evidence tampered externally → integrity check fails → access blocked + alert
5. Custody record written for: upload, access, export
6. Export requires reason; export audit log captures exporter + hash
7. Camera sightings on map show camera location, not a person's GPS location
8. In-app notification delivered within 5s of event (pilot target)

---

## Stage 7 — Integration, Deployment, and Security Hardening

**Goal:** Production-ready deployment with monitoring, backups, disaster recovery, and security testing completed.

**Estimated effort:** 3–4 developer-weeks

**Prerequisite:** Stage 6 accepted. Pilot server infrastructure provisioned. Open Questions I-01 to I-10 (from INFRASTRUCTURE_REQUIREMENTS.md) confirmed.

### Milestones

#### 7.1 — Production Docker configuration
- Production Dockerfile (multi-stage, non-root user, read-only filesystem)
- Production `docker-compose.yml` with secrets from environment (no dev mounts)
- Nginx production config: TLS, HSTS, rate limiting, WebSocket proxy
- MinIO production config: TLS, SSE enabled
- All base images pinned to specific digest hashes

#### 7.2 — Deployment automation
- Deployment script: pull, build, migrate, collect static, restart services, smoke test
- Zero-downtime deployment pattern (blue-green or rolling via Compose)
- Rollback procedure documented and tested

#### 7.3 — Backup and recovery
- PostgreSQL WAL archiving configured; daily `pg_dump` to encrypted remote
- MinIO evidence bucket replicated to secondary location
- Restore procedures tested in staging environment
- RPO/RTO targets measured and documented

#### 7.4 — Monitoring and alerting wiring
- All Prometheus metrics scrapers configured
- Grafana dashboards built and exported as code (dashboard JSON in repo)
- PagerDuty or alertmanager webhooks configured for critical alerts (TBD-Q)
- Alert runbooks written for every critical alert

#### 7.5 — Security hardening and testing
- `bandit` and `semgrep` SAST passing with no high/critical findings
- `pip-audit` dependency scan: no known vulnerabilities in production dependencies
- OWASP ZAP baseline scan; findings triaged and resolved
- Penetration test by authorized professionals (TBD-Q: scheduling)
- Authentication edge case tests: brute force, session fixation, CSRF
- Privilege escalation test suite
- Evidence integrity test suite
- Audit log tamper-resistance verified

#### 7.6 — Operational documentation
- DEPLOYMENT_GUIDE.md: step-by-step deployment procedures
- TESTING_STRATEGY.md: test plan, coverage requirements, CI pipeline
- CAMERA_INTEGRATION_GUIDE.md: ONVIF/RTSP connector setup
- VIDEO_PROCESSING_ARCHITECTURE.md: video pipeline design
- AI_ANALYTICS_DESIGN.md: model framework and analytics design
- Operator runbook: common operational tasks and troubleshooting

**Stage 7 Acceptance Criteria:**
1. Full deployment from zero to running in < 2 hours using the deployment script
2. Rollback procedure tested in staging
3. Backup restore test passes; RPO/RTO measured
4. All critical security findings from SAST/ZAP resolved
5. All Grafana dashboards showing real metrics
6. All alert thresholds firing correctly in a staged test

---

## Stage 8 — Pilot Validation

**Goal:** Deploy in the defined, authorized test environment. Measure real performance. Meet acceptance criteria before any expansion.

**Duration:** Ongoing; not time-boxed until criteria are met.

**Prerequisite:** Stage 7 accepted. Test cameras or authorized pilot cameras available. DSS authorization for pilot cameras confirmed.

### Pilot Acceptance Measurements

All measurements performed under realistic load with real or high-fidelity mock cameras. Each measurement states its assumptions.

| Metric | Target | Method |
|---|---|---|
| Camera connection success rate | > 95% of authorized cameras | Automated connection test script |
| Stream stability (uptime) | > 99% over 7-day test | Stream health monitor data |
| Live stream end-to-end latency | ≤ 3 s (P95) | Timestamp injected at source; measured at browser |
| Bandwidth consumption per camera | Within planned budget | Network monitoring |
| AI analytics throughput | Per-model measurement | Events/sec under load |
| AI event false positive rate (after review) | < threshold agreed with DSS | Review outcome data from operators |
| Storage consumption (actual vs estimate) | Within 20% of estimate | MinIO metrics |
| Gateway recovery after network interruption | < 60 s reconnect; no event loss | Simulated outage test |
| System availability (central platform) | ≥ 99.5% during operational hours | Uptime monitoring |
| Operator task completion | Control room operator completes key tasks without confusion | Structured user test |

### Expansion Gate

BeeVision does not expand beyond the pilot until:
1. All above measurements meet their targets.
2. Security test findings are resolved.
3. DSS technical team formally accepts the pilot.
4. Capacity plan for expanded deployment is validated against pilot measurements.

---

## Cross-Cutting Concerns (All Stages)

These are not stage-specific — they apply throughout development:

| Concern | Rule |
|---|---|
| Testing | Every new feature has unit tests. Business logic tests target ≥ 80% coverage. No feature is "done" without tests. |
| Security | No feature merges with open high/critical security findings. |
| Documentation | Every new module updates the relevant doc. Architecture changes update SYSTEM_ARCHITECTURE.md. |
| Audit | Every new sensitive operation registers an audit trigger. |
| Synthetic data | No real camera footage, credentials, or personal data in development or CI. |
| Code review | All code is reviewed before merge (minimum: 1 reviewer per change). |
| Changelog | CHANGELOG.md updated at the end of every milestone. |
| Open questions | OPEN_QUESTIONS.md reviewed at the start of every milestone; resolved items closed, new items added. |

---

## Dependency and Risk Register

| ID | Dependency / Risk | Affects | Mitigation |
|---|---|---|---|
| R-01 | DSS camera inventory not provided | Stage 4 | Mock RTSP streams used; real integration deferred |
| R-02 | DSS authorization for pilot cameras delayed | Stage 8 | Architecture unblocked; pilot cameras confirmed separately |
| R-03 | Pilot server hardware not provisioned | Stage 7 | Staging environment must be available no later than Stage 6 |
| R-04 | GPU not available for AI analytics | Stage 5 | CPU inference path is functional; GPU required for scale |
| R-05 | ONVIF compatibility of real cameras unknown | Stage 4 | Extensible connector; NVR integration fallback |
| R-06 | NIN/identity verification API authorization | Stage 6 | Adapter interface ready; integration disabled until authorized |
| R-07 | DSS network/VPN for gateway connectivity unclear | Stage 4 | Gateway mock/local test deferred to Stage 7 with real infra |
| R-08 | Legal retention periods not defined | Stage 6 | Configurable; default applied; policy confirmed before pilot |
| R-09 | Penetration test scheduling | Stage 7 | Engage authorized testers no later than Stage 6 start |
| R-10 | Scope creep on AI features | Stage 5 | Non-identifying analytics first; biometric module gated |
