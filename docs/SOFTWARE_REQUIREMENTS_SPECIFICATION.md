# BeeVision — Software Requirements Specification

**Version:** 0.1.0 (Pre-implementation)
**Status:** Stage 1 — Technical Foundation
**Date:** 2026-11-28
**Prepared by:** Beesolvix Consulting & Solutions

Requirements are numbered for traceability. Each requirement has a unique ID, priority (M = Must, S = Should, C = Could), and acceptance criteria. Requirements marked **TBD-Q** depend on an answer in `OPEN_QUESTIONS.md`.

---

## 1. Functional Requirements

### 1.1 Authentication & Authorization (Module: accounts)

| ID | Requirement | Priority |
|---|---|---|
| FR-AUTH-01 | Users shall log in with username/email and password over HTTPS | M |
| FR-AUTH-02 | Password policy: minimum 12 characters, complexity rules, dictionary check, reuse prevention (last 10) | M |
| FR-AUTH-03 | MFA (TOTP) shall be available and mandatory for privileged roles | M |
| FR-AUTH-04 | Sessions shall expire after configurable inactivity (default 30 min) and absolute lifetime (default 12 h) | M |
| FR-AUTH-05 | Accounts shall lock for a configurable period after 5 failed attempts; lockout events are audited | M |
| FR-AUTH-06 | Login throttling per account and per source IP | M |
| FR-AUTH-07 | RBAC with the 8 defined roles and granular permissions (see 1.1.1) | M |
| FR-AUTH-08 | All authentication events (success, failure, lockout, logout, MFA changes) are audit-logged | M |
| FR-AUTH-09 | Session list and forced logout available to Security Administrators | S |

#### 1.1.1 Permission model (granular, additive-deny by default)

Permissions follow the pattern `<action>_<resource>`. Key examples:

- `view_camera`, `add_camera`, `change_camera`, `delete_camera`
- `view_camera_credentials` (separate from camera view — restricted to Technical Engineer / Security Administrator)
- `view_stream`, `export_recording`
- `view_incident`, `assign_incident`, `resolve_incident`
- `create_case`, `view_case`, `attach_evidence_to_case`
- `upload_evidence`, `verify_evidence`, `export_evidence`
- `view_audit_log`, `export_audit_log`
- `manage_users`, `manage_roles`, `manage_integrations`, `manage_gateways`

A user who can view a camera **cannot** by default view its stored credentials or export its recordings.

### 1.2 Organizations & Locations (Modules: organizations, locations)

| ID | Requirement | Priority |
|---|---|---|
| FR-ORG-01 | Hierarchical organizations: national → region → state/command → unit | M |
| FR-ORG-02 | Cameras, incidents, and cases are scoped to organizations; access respects the user's scope | M |
| FR-LOC-01 | Locations stored with PostGIS geometry; regions and zones are polygons, camera sites are points | M |
| FR-LOC-02 | Location hierarchy: country → region → state → site | M |

### 1.3 Camera Management (Module: cameras)

| ID | Requirement | Priority |
|---|---|---|
| FR-CAM-01 | Camera registration with: unique ID, name, manufacturer, model, serial, protocol support, location, coordinates, install date, gateway assignment | M |
| FR-CAM-02 | Camera states per the state machine in `SYSTEM_ARCHITECTURE.md` §10 | M |
| FR-CAM-03 | `last_successful_connection` timestamp maintained by stream health monitor | M |
| FR-CAM-04 | Camera credentials stored encrypted at rest (Fernet/AES); plaintext never rendered in UI, logs, or API responses | M |
| FR-CAM-05 | Credential access separately permissioned and audit-logged | M |
| FR-CAM-06 | Camera health metrics: connectivity, stream resolution, fps, packet loss, freeze detection | M |
| FR-CAM-07 | Camera authorization workflow: submit request → stakeholder approval → state transition, all audited | M |
| FR-CAM-08 | Bulk import of approved camera inventories (CSV) | S |

### 1.4 Video Management (Modules: video_management, video_ingestion)

| ID | Requirement | Priority |
|---|---|---|
| FR-VID-01 | Authorized live viewing via token-gated stream endpoints (HLS low-latency) | M |
| FR-VID-02 | Configurable multi-camera layouts (1/4/6/9/16) per operator | M |
| FR-VID-03 | Camera grouping by location, organization, or custom group | M |
| FR-VID-04 | Stream profiles: main/substream selection, resolution, bitrate, GOP | M |
| FR-VID-05 | Recording metadata index (camera, start, end, storage reference) | M |
| FR-VID-06 | Playback of authorized recordings with time-scrubbing | M |
| FR-VID-07 | Time-based footage search: camera + time window → available segments | M |
| FR-VID-08 | Stream health monitoring with automatic offline detection and operator alert | M |
| FR-VID-09 | Graceful handling of network interruption: reconnect with backoff, session resume | M |
| FR-VID-10 | Frame data never passes through Django HTTP request handlers | M (architectural) |

### 1.5 AI Video Analytics (Modules: video_analytics, AI service)

| ID | Requirement | Priority |
|---|---|---|
| FR-AI-01 | Modular analytics: each analyzer is an independent, versioned, testable unit | M |
| FR-AI-02 | Initial analytics: motion, person, vehicle, vehicle classification, intrusion, line-crossing, crowd density, tampering, scene change | M |
| FR-AI-03 | Every event carries: camera, model ID, model version, config, confidence, timestamp, frame reference | M |
| FR-AI-04 | All events are reviewable: operator confirms, dismisses, or escalates; every review action audited | M |
| FR-AI-05 | Analytics are opt-in per camera via analytics configuration assignment | M |
| FR-AI-06 | Model registry: identifier, version, config, evaluation metrics, deployment status | M |
| FR-AI-07 | Model performance monitoring: event volume, confidence distribution, review outcomes | M |
| FR-AI-08 | No automated verdicts; no automated action from events | M (governance) |
| FR-AI-09 | GPU acceleration when available; CPU fallback path | S |

### 1.6 Incidents (Module: incidents)

| ID | Requirement | Priority |
|---|---|---|
| FR-INC-01 | Incident registration: category, severity, description, timestamps, related cameras, related recordings | M |
| FR-INC-02 | Status workflow: Open → In Progress → Resolved → Closed, plus Escalated | M |
| FR-INC-03 | Assignment to officers; reassignment history retained | M |
| FR-INC-04 | Investigation notes with timestamps and authors | M |
| FR-INC-05 | Resolution information and complete activity history | M |

### 1.7 Investigations (Module: investigations)

| ID | Requirement | Priority |
|---|---|---|
| FR-INV-01 | Case registration with system-generated reference number (format TBD-Q) | M |
| FR-INV-02 | Assigned investigators with scope-limited access | M |
| FR-INV-03 | Case camera scope: only listed cameras are searchable within the case | M |
| FR-INV-04 | Time-window selection per case and per camera | M |
| FR-INV-05 | Footage retrieval requests routed to Evidence Officers | M |
| FR-INV-06 | Event correlation: AI events, incidents, and sightings within case scope/time | M |
| FR-INV-07 | Review and approval workflow for case closure | M |
| FR-INV-08 | Biometric search is a separate restricted module behind independent authorization; not built in the initial release | M (governance) |

### 1.8 Evidence (Module: evidence)

| ID | Requirement | Priority |
|---|---|---|
| FR-EV-01 | Secure upload with server-side encryption at rest | M |
| FR-EV-02 | SHA-256 hash computed at upload; integrity re-verification on access | M |
| FR-EV-03 | Evidence metadata: uploader, case/incident link, source camera, capture time, description | M |
| FR-EV-04 | Chain-of-custody records: every transfer, access, export logged with actor and timestamp | M |
| FR-EV-05 | Export requires `export_evidence` permission + reason; exports audited and watermarked where feasible | M |
| FR-EV-06 | Retention policies per evidence class; deletion workflow with dual authorization | M |
| FR-EV-07 | Evidence records are immutable: corrections create new versions, never overwrite | M |

### 1.9 Mapping (Module: maps)

| ID | Requirement | Priority |
|---|---|---|
| FR-MAP-01 | Map display of camera locations, IDs, connection status | M |
| FR-MAP-02 | Gateway locations and health overlay | M |
| FR-MAP-03 | Incident locations with time filter | M |
| FR-MAP-04 | Camera sightings shown as "sighting at camera X, time T" — never as a person's GPS location | M (governance) |
| FR-MAP-05 | Mapping provider configurable; self-hosted OpenStreetMap tiles as default | M |

### 1.10 Notifications (Module: notifications)

| ID | Requirement | Priority |
|---|---|---|
| FR-NOT-01 | Configurable rules: camera offline, gateway failure, system health, AI events, incident updates, evidence workflow | M |
| FR-NOT-02 | Channels: in-app (WebSocket), email; SMS via approved provider (TBD-Q) | M |
| FR-NOT-03 | Per-role and per-organization routing | M |
| FR-NOT-04 | Delivery tracking and retry | S |

### 1.11 Audit (Module: audit_logs)

| ID | Requirement | Priority |
|---|---|---|
| FR-AUD-01 | All operations listed in Security Architecture §audit-triggers are logged | M |
| FR-AUD-02 | Audit records are append-only at the application layer; no UPDATE/DELETE API exists | M |
| FR-AUD-03 | Database-level protection (revoke UPDATE/DELETE on the audit table) (TBD-Q: WORM storage) | M |
| FR-AUD-04 | Audit search and export for Auditor role | M |

### 1.12 Identity Verification (Module: identity_verification)

| ID | Requirement | Priority |
|---|---|---|
| FR-IDV-01 | All external identity verification disabled until DSS authorization and API access are confirmed | M (governance) |
| FR-IDV-02 | Adapter interface ready; mock provider for development | M |

---

## 2. Non-Functional Requirements

| ID | Category | Requirement |
|---|---|---|
| NFR-01 | Security | All external traffic over TLS 1.2+; internal service-to-service traffic over TLS or isolated private networks |
| NFR-02 | Security | Encryption at rest for evidence, recordings, and camera credentials |
| NFR-03 | Security | No secrets in code, logs, or images; environment-based config only |
| NFR-04 | Performance | UI interactions < 500 ms server response (P95) excluding video |
| NFR-05 | Performance | Live stream end-to-end latency target ≤ 3 s for HLS (pilot measure; do not claim until measured) |
| NFR-06 | Scalability | Architecture supports horizontal scaling of web, worker, video, and AI services |
| NFR-07 | Availability | Pilot target 99.5% for central platform during operational hours (TBD-Q for formal SLA) |
| NFR-08 | Recoverability | Stream and gateway reconnection after network interruption without operator intervention |
| NFR-09 | Recoverability | RPO ≤ 15 min for database via WAL archiving; RTO ≤ 4 h (pilot targets) |
| NFR-10 | Auditability | Audit records retained per DSS retention policy (TBD-Q) |
| NFR-11 | Maintainability | All services containerized; one-command dev environment |
| NFR-12 | Testability | Core business logic test coverage ≥ 80% |
| NFR-13 | Usability | Control room operator can go from login to a 16-camera wall in ≤ 5 clicks |
| NFR-14 | Compliance | Data minimization: no personal data in development fixtures; synthetic data only |
| NFR-15 | Observability | Every service exposes Prometheus metrics; centralized Grafana dashboards |

---

## 3. Capacity Assumptions (Explicit, To Be Validated)

No throughput or camera-count claims are made. The pilot must measure:

- Cameras per gateway before stream degradation
- Concurrent HLS viewers per video service node
- AI inference throughput per GPU/CPU node
- Storage consumption per camera per day at each stream profile
- Recovery time after gateway network interruption

Every published capacity figure will state: resolution, fps, codec, bitrate, retention, and number of cameras assumed.

---

## 4. Acceptance Criteria — Stage 2 (Project Foundation)

The next milestone is complete when:

1. `docker compose up` starts: PostgreSQL+PostGIS, Redis, Django, Celery worker, Nginx, MinIO.
2. Django migrations apply cleanly; health endpoint returns 200.
3. Tailwind build pipeline produces a styled base template.
4. Celery executes a sample task through Redis.
5. pytest runs with a passing smoke test of the config.
6. Linting (ruff) and type checking (mypy, lenient) pass.
7. No secrets are committed; `.env.example` documents every variable.
