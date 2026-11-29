# BeeVision — Database Design

**Version:** 0.1.0 (Pre-implementation)
**Status:** Stage 1 — Technical Foundation
**Date:** 2026-11-28
**Prepared by:** Beesolvix Consulting & Solutions

Primary store: PostgreSQL 15+ with PostGIS. Conventions: UUID primary keys (`django.db.models.UUIDField`), `created_at`/`updated_at` on every table, soft-delete via `is_active` where operational history must be preserved, no hard deletes on audited entities.

---

## 1. Entity Overview (ER Summary)

```
Organization 1─* User
Organization 1─* Location (hierarchical self-FK)
Location 1─* Camera
Gateway 1─* Camera
Camera 1─* StreamSession
Camera 1─* CameraHealthCheck
Camera 1─* Recording
Camera 1─* AnalyticsEvent
Organization 1─* Incident
Incident *─* Camera (IncidentCamera)
Incident 1─* InvestigationCase (optional)
InvestigationCase *─* Camera (CaseCamera)
InvestigationCase 1─* Evidence
Evidence 1─* EvidenceCustodyRecord
Evidence 1─* EvidenceExport
Camera 1─1 CameraCredential (encrypted, restricted)
AnalyticsModel 1─* AnalyticsConfiguration
AnalyticsConfiguration 1─* Camera (per-camera assignment)
NotificationRule 1─* Notification
User *─* Notification
```

---

## 2. Table Definitions

### 2.1 accounts

**users** (extends `AbstractUser`)

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| username | VARCHAR(150) unique | |
| email | VARCHAR(254) unique | |
| organization_id | FK organizations | |
| role_id | FK roles | Denormalized from group; single role per user |
| mfa_secret | BYTEA | Encrypted TOTP seed |
| mfa_enabled | BOOLEAN default false | |
| is_service_account | BOOLEAN default false | For internal service tokens |
| failed_login_count | INT default 0 | |
| locked_until | TIMESTAMPTZ NULL | |
| password_changed_at | TIMESTAMPTZ | |
| last_login_ip | INET NULL | |
| created_at / updated_at | TIMESTAMPTZ | |

**roles** (seeded, maps to Django Groups)

| Column | Type |
|---|---|
| id | UUID PK |
| name | VARCHAR(100) unique — System Administrator, Security Administrator, Operations Supervisor, Control Room Operator, Investigator, Evidence Officer, Technical Engineer, Auditor |
| description | TEXT |
| is_privileged | BOOLEAN (drives mandatory MFA) |

**role_permissions** — join of role × permission (mirrors Django's Group/Permission, explicitly seeded so permissions are auditable and code-reviewable).

**user_sessions** (extends Django session with metadata)

| Column | Type |
|---|---|
| id | UUID PK |
| user_id | FK users |
| session_key | VARCHAR(40) unique |
| ip_address | INET |
| user_agent | VARCHAR(300) |
| created_at, last_activity, expires_at | TIMESTAMPTZ |
| revoked_at | TIMESTAMPTZ NULL |

### 2.2 organizations

**organizations** (self-referencing hierarchy)

| Column | Type |
|---|---|
| id | UUID PK |
| parent_id | FK organizations NULL |
| name | VARCHAR(200) |
| org_type | ENUM: national, regional, state_command, unit |
| code | VARCHAR(20) unique |
| created_at / updated_at | TIMESTAMPTZ |

### 2.3 locations

**locations**

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| parent_id | FK locations NULL | country → region → state → site |
| name | VARCHAR(200) | |
| level | ENUM: country, region, state, site | |
| geom | GEOMETRY | POLYGON for regions/states, POINT for sites |
| organization_id | FK organizations | Owning org |
| created_at / updated_at | TIMESTAMPTZ | |

Index: GIST on `geom` for spatial queries.

### 2.4 cameras

**cameras**

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| code | VARCHAR(30) unique | Human-readable ID, e.g. `ABJ-CENTRAL-0142` |
| name | VARCHAR(200) | |
| manufacturer | VARCHAR(100) | |
| model | VARCHAR(100) | |
| serial_number | VARCHAR(100) NULL | |
| protocols | VARCHAR[] | e.g. `['ONVIF_T','RTSP']` |
| location_id | FK locations | |
| coordinates | GEOMETRY(POINT, 4326) | |
| gateway_id | FK gateways NULL | NULL = direct connection |
| organization_id | FK organizations | Owner/scope |
| status | ENUM: registered, discovered, authorization_pending, authorized, connected, offline, unsupported, disabled | State machine, §10 of architecture |
| authorized_at | TIMESTAMPTZ NULL | |
| authorized_by | FK users NULL | |
| authorization_reference | VARCHAR(100) NULL | Document/permit reference |
| last_successful_connection | TIMESTAMPTZ NULL | |
| recording_capable | BOOLEAN | |
| install_date | DATE | |
| notes | TEXT | |
| created_at / updated_at | TIMESTAMPTZ | |

Indexes: `status`, `gateway_id`, `location_id`, GIST `coordinates`, unique `(organization_id, code)`.

**camera_credentials** (separate table for restricted access)

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| camera_id | FK cameras unique | |
| username | VARCHAR(100) | |
| password_encrypted | BYTEA | Fernet/AES-GCM; key from KMS/env, never in DB |
| rtsp_url | TEXT | |
| onvif_device_url | TEXT NULL | |
| updated_by | FK users | |
| updated_at | TIMESTAMPTZ | Every write audited |

**camera_health_checks**

| Column | Type |
|---|---|
| id | UUID PK |
| camera_id | FK cameras |
| checked_at | TIMESTAMPTZ |
| is_reachable | BOOLEAN |
| stream_resolution | VARCHAR(20) NULL |
| fps_reported | INT NULL |
| packet_loss_pct | NUMERIC(5,2) NULL |
| status | ENUM: ok, degraded, offline |
| detail | JSONB |

Retention: partition or prune by `checked_at` (configurable, default 90 days).

### 2.5 gateways

**gateways**

| Column | Type |
|---|---|
| id | UUID PK |
| name | VARCHAR(200) |
| code | VARCHAR(20) unique |
| location_id | FK locations |
| coordinates | GEOMETRY(POINT, 4326) |
| organization_id | FK organizations |
| api_token_hash | VARCHAR(128) | Gateway authenticates with token |
| status | ENUM: pending, active, disconnected, disabled |
| last_heartbeat_at | TIMESTAMPTZ NULL |
| firmware_version | VARCHAR(50) NULL |
| config | JSONB | Bandwidth policy, buffer limits |
| created_at / updated_at | TIMESTAMPTZ |

**gateway_sync_events** (queued events replayed on reconnect)

| Column | Type |
|---|---|
| id | UUID PK |
| gateway_id | FK gateways |
| event_type | VARCHAR(50) |
| payload | JSONB |
| occurred_at, synced_at | TIMESTAMPTZ |

### 2.6 video_management

**stream_profiles**

| Column | Type |
|---|---|
| id | UUID PK |
| name | VARCHAR(100) |
| source | ENUM: main, sub |
| width, height | INT |
| fps | INT |
| bitrate_kbps | INT |
| codec | ENUM: h264, h265 |
| gop | INT |

**stream_sessions** (each live-view activation)

| Column | Type |
|---|---|
| id | UUID PK |
| camera_id | FK cameras |
| requested_by | FK users |
| profile_id | FK stream_profiles |
| started_at, ended_at | TIMESTAMPTZ |
| state | ENUM: starting, active, failed, ended |
| stream_url | TEXT | Token-gated, time-limited |
| failure_reason | VARCHAR(300) NULL |

**camera_layouts** (operator wall configurations)

| Column | Type |
|---|---|
| id | UUID PK |
| user_id | FK users |
| name | VARCHAR(100) |
| grid | ENUM: 1x1, 2x2, 3x3, 4x4 |
| cameras | UUID[] ordered |

**recordings** (metadata; files in object storage)

| Column | Type |
|---|---|
| id | UUID PK |
| camera_id | FK cameras |
| started_at, ended_at | TIMESTAMPTZ |
| storage_key | VARCHAR(300) | S3 object key |
| file_size_bytes | BIGINT |
| codec, resolution, fps | metadata |
| sha256 | CHAR(64) |
| retention_until | TIMESTAMPTZ |
| created_at | TIMESTAMPTZ |

Index: `(camera_id, started_at)` for time-window search.

### 2.7 video_analytics

**analytics_models**

| Column | Type |
|---|---|
| id | UUID PK |
| identifier | VARCHAR(100) — e.g. `yolov8-person-detect` |
| version | VARCHAR(20) |
| task_type | ENUM: motion, person, vehicle, vehicle_class, intrusion, line_crossing, crowd_density, tampering, scene_change, object |
| config_schema | JSONB |
| evaluation_metrics | JSONB — mAP/precision/recall from validated tests |
| deployment_status | ENUM: registered, staging, production, retired |
| artifact_uri | TEXT | Model weights location |
| created_at / updated_at | TIMESTAMPTZ |

Unique: `(identifier, version)`.

**analytics_configurations** (per-camera assignment)

| Column | Type |
|---|---|
| id | UUID PK |
| model_id | FK analytics_models |
| camera_id | FK cameras |
| params | JSONB — thresholds, zones, lines |
| is_active | BOOLEAN |
| created_by, created_at | |

**analytics_events**

| Column | Type |
|---|---|
| id | UUID PK |
| camera_id | FK cameras |
| config_id | FK analytics_configurations |
| model_id | FK analytics_models |
| event_type | VARCHAR(50) |
| confidence | NUMERIC(5,4) |
| occurred_at | TIMESTAMPTZ |
| payload | JSONB — boxes, zones, counts |
| frame_ref | TEXT NULL | Keyframe storage key |
| review_status | ENUM: pending, confirmed, dismissed, escalated NULL |
| reviewed_by | FK users NULL |
| reviewed_at | TIMESTAMPTZ NULL |

Indexes: `(camera_id, occurred_at)`, `(review_status)`, partial index on `review_status = 'pending'`.

### 2.8 incidents

**incidents**

| Column | Type |
|---|---|
| id | UUID PK |
| reference | VARCHAR(30) unique — generated |
| organization_id | FK organizations |
| category | ENUM: intrusion, theft, vandalism, traffic, public_safety, suspicious_activity, technical, other |
| severity | ENUM: low, medium, high, critical |
| title | VARCHAR(200) |
| description | TEXT |
| occurred_at | TIMESTAMPTZ |
| location_id | FK locations NULL |
| coordinates | GEOMETRY(POINT) NULL |
| status | ENUM: open, in_progress, escalated, resolved, closed |
| assigned_to | FK users NULL |
| created_by | FK users |
| resolved_at | TIMESTAMPTZ NULL |
| resolution_summary | TEXT NULL |
| created_at / updated_at | TIMESTAMPTZ |

**incident_cameras** — join (incident_id, camera_id, unique together).
**incident_recordings** — join (incident_id, recording_id).
**incident_notes** — id, incident_id, author_id, body, created_at (append-only).
**incident_activity_log** — id, incident_id, actor_id, action, detail JSONB, created_at (append-only).

### 2.9 investigations

**investigation_cases**

| Column | Type |
|---|---|
| id | UUID PK |
| reference | VARCHAR(30) unique — format TBD-Q |
| title | VARCHAR(200) |
| incident_id | FK incidents NULL |
| organization_id | FK organizations |
| status | ENUM: open, under_review, closed, archived |
| lead_investigator_id | FK users |
| opened_at, closed_at | TIMESTAMPTZ |
| summary | TEXT |
| created_by | FK users |

**case_cameras** — join (case_id, camera_id). Investigators can only access cameras linked to their cases.
**case_time_windows** — case_id, camera_id, start_at, end_at (the authorized search window).
**case_investigators** — join (case_id, user_id).
**case_notes** — id, case_id, author_id, body, created_at (append-only).
**case_approvals** — case_id, approver_id, decision ENUM(approved, rejected, changes_requested), note, decided_at.

### 2.10 evidence

**evidence_items**

| Column | Type |
|---|---|
| id | UUID PK |
| case_id | FK investigation_cases NULL |
| incident_id | FK incidents NULL |
| evidence_code | VARCHAR(30) unique |
| description | TEXT |
| source_camera_id | FK cameras NULL |
| capture_started_at, capture_ended_at | TIMESTAMPTZ NULL |
| uploaded_by | FK users |
| uploaded_at | TIMESTAMPTZ |
| storage_key | VARCHAR(300) | S3 key, SSE |
| file_size_bytes | BIGINT |
| sha256 | CHAR(64) | Computed at upload; re-verified on access |
| media_type | ENUM: video_clip, image, document, data_export, other |
| retention_class | ENUM: case_active, case_closed, standard, extended (TBD-Q policy) |
| retention_until | TIMESTAMPTZ NULL |
| current_version | INT | 1..n |

**evidence_versions** — id, evidence_id, version_no, storage_key, sha256, uploaded_by, uploaded_at, change_reason. Immutable.

**custody_records** (chain of custody, append-only)

| Column | Type |
|---|---|
| id | UUID PK |
| evidence_id | FK evidence_items |
| action | ENUM: uploaded, accessed, transferred, exported, verified, retention_applied, deleted |
| actor_id | FK users |
| performed_at | TIMESTAMPTZ |
| from_party, to_party | VARCHAR(200) NULL |
| purpose | VARCHAR(300) |
| integrity_verified | BOOLEAN |

**evidence_exports** — id, evidence_id, exported_by, reason, format, exported_at, watermark_applied BOOLEAN.

### 2.11 notifications

**notification_rules** — id, name, event_type (camera_offline, gateway_down, system_health, ai_event, incident_update, evidence_update), condition JSONB, role_targets UUID[], org_targets UUID[], channels VARCHAR[], is_active.
**notifications** — id, rule_id, recipient_id, channel, subject, body, created_at, delivered_at, read_at, delivery_error.

### 2.12 audit_logs

**audit_records** (append-only)

| Column | Type |
|---|---|
| id | UUID PK |
| occurred_at | TIMESTAMPTZ | Server-generated |
| actor_id | FK users NULL | NULL for system actions |
| actor_ip | INET NULL | |
| action | VARCHAR(50) | e.g. `login_success`, `stream_access`, `evidence_export` |
| object_type | VARCHAR(50) | e.g. `camera` |
| object_id | UUID NULL | |
| detail | JSONB | No sensitive values — credential fields stripped |
| request_id | VARCHAR(40) | Correlates request-scoped events |

Protections: application code only INSERTs; Django user model permissions exclude change/delete; DB role for the app has UPDATE/DELETE revoked on this table (enforced in a post-migrate hook). Partitioning by month is planned for retention (TBD-Q: legal retention period).

### 2.13 maps

Reads `cameras`, `gateways`, `incidents` via PostGIS queries; no dedicated tables except:

**camera_sightings** (event: subject/vehicle observed at camera, time — not a person's location)

| Column | Type |
|---|---|
| id | UUID PK |
| camera_id, case_id | FK |
| observed_at | TIMESTAMPTZ |
| source_event_id | FK analytics_events NULL |
| detail | JSONB |
| recorded_by | FK users |

### 2.14 identity_verification

**identity_verification_requests** — id, case_id FK, requested_by, provider ENUM(mock, nin), status, request_ref, response_summary JSONB (no raw PII stored — TBD-Q), created_at. Disabled pending DSS authorization.

---

## 3. Integrity & Enforcement Rules

1. **Camera authorization**: `stream_sessions` and analytics assignment require camera `status IN (authorized, connected)` — enforced in the service layer and a DB CHECK-backed trigger candidate for review.
2. **Credential isolation**: no FK path exposes `camera_credentials` except through explicitly permissioned services; serializer never includes the encrypted blob.
3. **Append-only tables**: `audit_records`, `incident_notes`, `case_notes`, `custody_records`, `incident_activity_log`. Enforced via revoked UPDATE/DELETE on a dedicated least-privilege DB role.
4. **Soft deletes**: cameras, incidents, cases, evidence use `is_active`/status rather than row deletion, so history and custody survive.
5. **Time consistency**: all timestamps TIMESTAMPTZ in UTC.
6. **PII minimization**: no national identifiers, no biometric templates in the core schema. The biometric module, if ever approved, is a separate database.

---

## 4. Migration & Versioning Strategy

- One Django migration per app change; never edit applied migrations.
- Seed data (roles, permissions, initial locations) via idempotent data migrations or management commands, executed once, audited.
- PostGIS enabled in a base migration of `locations`.
- Partition management (health checks, audit) as a documented maintenance command with a dry-run mode.

---

## 5. Open Design Decisions

| # | Decision | Default | Awaiting |
|---|---|---|---|
| D1 | Audit WORM storage (hardware/appliance) vs DB-enforced append-only | DB-enforced now | DSS input |
| D2 | Case reference number format | `CASE-YYYY-NNNN` | DSS input |
| D3 | Evidence retention periods per class | 90 days / case-bound | DSS policy |
| D4 | Partitioning vendor tooling vs manual | Manual SQL partitions | Scale experience from pilot |
| D5 | Biometric module data store | Separate database if approved | Legal authorization |
