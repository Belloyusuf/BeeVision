# BeeVision — System Architecture

**Version:** 0.1.0 (Pre-implementation)
**Status:** Stage 1 — Technical Foundation
**Date:** 2026-11-28
**Prepared by:** Beesolvix Consulting & Solutions (Principal Architect)

---

## 1. Architectural Philosophy

BeeVision is built around four core principles:

1. **Separation of concerns at layer boundaries.** Django is a management and coordination system — not a video processing engine. Video, AI inference, and stream management run as independent services.
2. **Authorization as a first-class system state.** A camera passes through distinct states: Registered → Discovered → Authorization Pending → Authorized → Connected. Technical reachability is never treated as legal authorization.
3. **Modular extensibility.** Every integration with external systems — cameras, NVRs, identity services, mapping providers — sits behind an adapter interface. Adding a new manufacturer or protocol must not require changes to core business logic.
4. **Pilot-first expansion.** The architecture is designed for scale, but the deployment strategy gates expansion on validated pilot acceptance criteria.

---

## 2. High-Level System Layers

```
┌──────────────────────────────────────────────────────────────────────────┐
│                       LAYER C — Central Platform                          │
│                                                                            │
│  ┌────────────┐  ┌─────────────┐  ┌─────────────┐  ┌──────────────────┐ │
│  │ Django Web │  │ Video Svc   │  │  AI Svc     │  │  Storage Svc     │ │
│  │ App        │  │ (GStreamer/ │  │  (PyTorch/  │  │  (S3-compatible) │ │
│  │ DRF + HTMX │  │  FFmpeg)    │  │  OpenCV)    │  │                  │ │
│  └─────┬──────┘  └──────┬──────┘  └──────┬──────┘  └────────┬─────────┘ │
│        │                │                 │                   │           │
│  ┌─────┴────────────────┴─────────────────┴───────────────────┴────────┐  │
│  │         Internal Message Bus · Redis · Celery Task Queue            │  │
│  └─────┬───────────────────────────────────────────────────────────────┘  │
│        │                                                                   │
│  ┌─────┴──────────────────────────────────────────────────────────────┐   │
│  │            PostgreSQL + PostGIS  (Primary Data Store)              │   │
│  └────────────────────────────────────────────────────────────────────┘   │
│                                                                            │
│  ┌────────────────────────────────────────────────────────────────────┐   │
│  │            Prometheus + Grafana  (Infrastructure Monitoring)       │   │
│  └────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────┬──────────────────────────────────────────────┘
                              │  TLS / VPN
          ┌───────────────────┼────────────────────┐
          │                   │                    │
  ┌───────┴──────┐    ┌───────┴──────┐    ┌────────┴─────┐
  │  LAYER B     │    │  LAYER B     │    │  LAYER B     │
  │  Regional    │    │  Regional    │    │  Regional    │
  │  Gateway A   │    │  Gateway B   │    │  Gateway N   │
  └───────┬──────┘    └───────┬──────┘    └────────┬─────┘
          │                   │                    │
  ┌───────┴──────┐    ┌───────┴──────┐    ┌────────┴─────┐
  │  LAYER A     │    │  LAYER A     │    │  LAYER A     │
  │  Authorized  │    │  Authorized  │    │  Authorized  │
  │  Cameras     │    │  Cameras     │    │  Cameras     │
  │  NVR · VMS   │    │  NVR · VMS   │    │  NVR · VMS   │
  └──────────────┘    └──────────────┘    └──────────────┘
```

---

## 3. Layer A — Camera Infrastructure

### Responsibility
Represents the physical and logical layer of CCTV devices that BeeVision is authorized to integrate with.

### Supported Device Types
- Government-installed CCTV cameras
- Authorized private CCTV systems
- Traffic monitoring cameras
- Institutional security cameras
- Network Video Recorders (NVRs)
- Compatible Video Management Systems (VMS)

### Supported Protocols
| Protocol | Use Case |
|---|---|
| ONVIF Profile T | Live streaming, PTZ control, event subscriptions |
| ONVIF Profile G | Authorized recording and playback workflows |
| RTSP | Direct stream access where ONVIF is unavailable |
| Proprietary APIs | Supported via manufacturer-specific adapters |

### Design Constraints
- Not all cameras support ONVIF or RTSP. The connector architecture accommodates devices with partial protocol support.
- BeeVision does not perform internet-wide scanning, credential guessing, or authentication bypass.
- Camera discovery operates only through approved inventories, authorized network ranges, and approved integration interfaces.

---

## 4. Layer B — Regional Edge Gateways

### Responsibility
Optional regional infrastructure nodes that sit between local camera deployments and the central platform. Gateways reduce bandwidth, improve resilience, and isolate local network operations from central connectivity dependencies.

### Gateway Functions
- Accept authorized camera registrations for local cameras
- Manage RTSP/ONVIF connections to local devices
- Perform local stream health monitoring
- Buffer permitted data during central connectivity interruptions
- Forward selected streams or analytics events to the central platform
- Resume synchronization after network recovery
- Report gateway health, camera status and connectivity metrics to the central platform

### Connectivity Support
| Connection Type | Handling |
|---|---|
| Fibre / high-bandwidth | Full stream forwarding where authorized |
| 4G / 5G | Substream forwarding, event-based retrieval |
| Intermittent / unstable | Local buffering, queued sync on reconnect |

### Bandwidth Design Rule
Do not transmit full high-resolution streams continuously when a lower-resolution substream or event-based retrieval is sufficient. The gateway selects the appropriate forwarding strategy based on configured policies and available bandwidth.

### Gateway Software Stack
- Lightweight Python service (not a full Django application)
- Local Redis for queue management
- Local SQLite or PostgreSQL for state persistence
- Communicates with central platform via authenticated TLS REST API or message queue
- Operates autonomously when disconnected from central platform

---

## 5. Layer C — Central Platform

### 5.1 Django Web Application

**Technology:** Python 3.11, Django 4.2 LTS, Django REST Framework, Django Channels (WebSocket only where required), HTMX, Tailwind CSS, Alpine.js (minimal use)

**Responsibilities:**
- Authentication, authorization, session management
- User and organization management
- Camera inventory and gateway management
- Incident and investigation management
- Evidence management
- Notification dispatch
- Audit log maintenance
- Dashboard and reporting UI
- REST API for internal services and authorized external consumers
- WebSocket connections for real-time control room updates

**What Django does NOT do:**
- Process raw video frames in HTTP request/response cycles
- Perform AI inference inline with web requests
- Transcode video streams
- Maintain persistent RTSP connections

### 5.2 Video Service

**Technology:** GStreamer, FFmpeg, OpenCV, Python

**Responsibilities:**
- Manage authorized RTSP stream connections
- Transcode streams to web-compatible formats (HLS/WebRTC where appropriate)
- Extract keyframes for thumbnail generation and analytics input
- Monitor stream health (packet loss, freeze detection, resolution change)
- Signal camera connectivity state changes to the Django application
- Provide stream endpoints to the Django web application for operator access

**Integration pattern:** The Django application sends stream management commands to the Video Service via Redis or an internal REST API. The Video Service reports status back via the same mechanism. Neither service calls into the other's internal business logic.

### 5.3 AI Analytics Service

**Technology:** PyTorch, OpenCV, Python, GPU acceleration where available

**Responsibilities:**
- Run configurable AI models against selected video frames or stream segments
- Generate structured analytics events (detections, crossings, density readings)
- Attach confidence scores, model version, and configuration to every event
- Write analytics events to the database for operator review
- Manage model deployment, versioning and performance monitoring
- Never produce automated verdicts — all events are reviewable by human operators

**Supported analytics categories (initial):**
- Motion detection
- Person detection
- Vehicle detection and classification
- Restricted-area intrusion detection
- Line-crossing detection
- Crowd density estimation
- Camera tampering detection
- Scene-change detection

**Model governance:** Every deployed model must carry an identifier, version, configuration record, confidence threshold, evaluation metrics baseline, and deployment status. Performance drift triggers alerts before it affects operational reliability.

### 5.4 Storage Service

**Technology:** S3-compatible object store (MinIO for self-hosted, or approved cloud-equivalent)

**Responsibilities:**
- Store evidence files with server-side encryption
- Store video clips associated with incidents and investigations
- Store AI event thumbnails and keyframes
- Enforce retention policies
- Provide authorized, time-limited download URLs
- Maintain access logs

**Evidence integrity:** Every stored file receives a cryptographic hash (SHA-256) at upload time. The hash is recorded in the database and verified on every access.

### 5.5 Message Bus and Task Queue

**Technology:** Redis (broker and cache), Celery (task workers)

**Responsibilities:**
- Decouple asynchronous workloads from HTTP request cycles
- Queue and retry: stream health checks, analytics event processing, notification dispatch, evidence integrity verification, audit log writes, gateway synchronization
- Provide caching for session data, rate-limit counters, and frequently accessed read-only data

---

## 6. Django Application Structure

```
beevision/
├── config/                      # Django settings, URL root, WSGI/ASGI entry points
│   ├── settings/
│   │   ├── base.py
│   │   ├── development.py
│   │   ├── production.py
│   │   └── test.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
│
├── apps/
│   ├── accounts/                # Authentication, users, MFA, sessions, lockout
│   ├── organizations/           # Organizational units, departments, regional structures
│   ├── locations/               # Physical locations, regions, zones (PostGIS)
│   ├── cameras/                 # Camera registry, status, health, credentials
│   ├── camera_connectors/       # Connector adapter interfaces and implementations
│   ├── gateways/                # Regional edge gateway management
│   ├── video_management/        # Stream profiles, layouts, recording metadata
│   ├── video_ingestion/         # Stream ingestion coordination with Video Service
│   ├── video_analytics/         # Analytics model registry, event storage, review
│   ├── incidents/               # Incident registration, assignment, resolution
│   ├── investigations/          # Case management, footage requests, notes
│   ├── evidence/                # Evidence upload, hashing, custody, export
│   ├── maps/                    # Geographic display, camera/incident overlays
│   ├── notifications/           # Notification rules, dispatch, delivery tracking
│   ├── audit_logs/              # Tamper-resistant audit record storage and query
│   ├── identity_verification/   # Restricted: external identity service integration
│   ├── infrastructure/          # System health, component status, admin tools
│   ├── reporting/               # Report generation, scheduled exports
│   └── dashboard/               # Operator dashboards, role-specific home views
│
├── services/
│   ├── video/                   # Video service client interfaces
│   ├── ai/                      # AI service client interfaces
│   ├── storage/                 # Storage service abstraction
│   └── integrations/            # External integration adapters (mapping, identity, etc.)
│
├── templates/                   # Django HTML templates
│   ├── base/
│   ├── accounts/
│   ├── cameras/
│   ├── dashboard/
│   └── ...
│
├── static/                      # Static assets (Tailwind output, JS, icons)
├── tests/                       # Test suite (mirrors apps/ structure)
├── docs/                        # Architecture and reference documentation
├── scripts/                     # Management and maintenance scripts
├── docker/                      # Dockerfile and Docker Compose definitions
└── requirements/
    ├── base.txt
    ├── development.txt
    ├── production.txt
    └── test.txt
```

### App Responsibility Summary

| App | Single Responsibility |
|---|---|
| `accounts` | Authentication, user profiles, MFA, sessions, lockout, password policy |
| `organizations` | Hierarchical organizational structure — agencies, departments, units |
| `locations` | Physical locations, regions, zones with PostGIS geometry |
| `cameras` | Camera registry: identity, protocol, location, status, credentials (encrypted) |
| `camera_connectors` | Adapter interfaces for ONVIF, RTSP, NVR proprietary APIs |
| `gateways` | Edge gateway registration, heartbeat, configuration, sync state |
| `video_management` | Stream profile definitions, multi-camera layout groups, recording metadata |
| `video_ingestion` | Commands to the Video Service, stream session tracking, health signals |
| `video_analytics` | Analytics model registry, deployed configurations, event storage, review |
| `incidents` | Incident lifecycle: creation, assignment, escalation, resolution |
| `investigations` | Case management, camera scope, time windows, evidence requests |
| `evidence` | Upload pipeline, hash verification, custody records, export controls |
| `maps` | PostGIS geographic queries, map overlay data APIs |
| `notifications` | Notification rules engine, delivery adapters (email, SMS, in-app) |
| `audit_logs` | Write-once audit record storage, query API for Auditor role |
| `identity_verification` | Restricted integration with approved external identity services |
| `infrastructure` | Component health API, system status dashboard, admin configuration |
| `reporting` | Report templates, scheduled generation, authorized export |
| `dashboard` | Role-specific home view composition using data from all other apps |

---

## 7. Service Interaction Patterns

### Pattern A — Command-then-poll (Stream Management)

```
Operator (browser)
  │── POST /cameras/{id}/stream/start ──► Django View
                                              │── Celery task: VideoService.start_stream(camera_id)
                                              │       │── Redis: set stream_session:{id} = STARTING
                                              │       │── VideoService API: POST /streams/
                                              │       └── Redis: set stream_session:{id} = ACTIVE | FAILED
                                              │── 200 OK (task accepted)
Operator polls /cameras/{id}/stream/status via HTMX until ACTIVE or FAILED
```

### Pattern B — Event push (AI Analytics)

```
AI Service
  │── Detects event (person in restricted zone)
  │── POST /internal/analytics/events/ ──► Django API (internal, auth-token-gated)
                                               │── Save AnalyticsEvent record
                                               │── Celery task: evaluate notification rules
                                               └── WebSocket push to subscribed operators
```

### Pattern C — Gateway synchronization

```
Regional Gateway
  │── Every 30s: POST /gateways/{id}/heartbeat ──► Django API
  │── Camera status changes: POST /gateways/{id}/camera-status ──► Django API
  │── On reconnect after outage: POST /gateways/{id}/sync ──► Django API
                                                                    │── Celery: process queued events
```

---

## 8. Data Flow — Live Stream Access

```
1. Operator requests live view for Camera X
2. Django checks: user has view_stream permission, Camera X is Authorized + Connected
3. Django checks: user's organization is authorized for Camera X
4. Django requests a time-limited stream token from Video Service
5. Video Service returns a stream URL (HLS/WebRTC endpoint)
6. Django renders the player URL to the operator's browser
7. Browser connects directly to Video Service stream endpoint using the token
8. Django audit log records: stream access, user, camera, timestamp
9. Token expires after configured session duration
```

---

## 9. Data Flow — AI Analytics Event

```
1. Camera X stream is active and assigned an analytics configuration
2. AI Service receives frame batches from Video Service
3. AI model runs inference; confidence threshold met for person detection
4. AI Service constructs AnalyticsEvent: camera_id, model_id, model_version,
   event_type, confidence, bounding_boxes, timestamp, frame_reference
5. AI Service posts event to Django internal API
6. Django stores event in video_analytics_events table
7. Celery worker evaluates notification rules — matches "intruder alert" rule
8. Celery dispatches notification to assigned operators
9. Operator reviews event, marks as confirmed or dismissed
10. Event review is recorded in audit log
```

---

## 10. Camera State Machine

```
         ┌─────────────┐
         │  REGISTERED  │  Camera record created by Technical Engineer
         └──────┬───────┘
                │  Network reachability confirmed
         ┌──────▼───────┐
         │  DISCOVERED   │  Camera is reachable but NOT yet authorized
         └──────┬───────┘
                │  Authorization request submitted
         ┌──────▼─────────────┐
         │ AUTHORIZATION      │  Awaiting DSS/stakeholder sign-off
         │ PENDING            │
         └──────┬─────────────┘
                │  Authorization granted
         ┌──────▼───────┐
         │  AUTHORIZED   │  Legal and operational clearance confirmed
         └──────┬───────┘
                │  Successful connection established
         ┌──────▼───────┐
         │  CONNECTED    │  Live stream active and healthy
         └──────┬───────┘
                │  Connection lost / health check fails
         ┌──────▼───────┐
         │   OFFLINE     │  Authorized but currently unreachable
         └──────┬───────┘
                │  Manually disabled or decommissioned
         ┌──────▼───────┐
         │   DISABLED    │  Removed from active monitoring
         └──────────────┘

Additional terminal states:
   UNSUPPORTED — camera protocol not compatible, documented for future support
```

---

## 11. External Integration Architecture

All external integrations are behind a defined interface. The system never calls external services directly from views or models.

```
beevision/services/integrations/
    base.py          # Abstract IntegrationAdapter base class
    mapping/
        base.py      # AbstractMappingProvider
        openstreetmap.py
        google_maps.py   # (requires separate API key authorization)
    identity/
        base.py      # AbstractIdentityVerificationProvider
        nin_adapter.py   # Nigeria NIN service (requires DSS authorization)
    notifications/
        base.py      # AbstractNotificationProvider
        email.py
        sms.py
    cameras/
        base.py      # AbstractCameraConnector
        onvif.py
        rtsp.py
        mock.py      # Safe mock for development
```

**Rules:**
- Adapters handle retries, timeouts, and error translation.
- Credentials are injected from environment configuration — never hardcoded.
- Each adapter has a circuit breaker to prevent cascading failures.
- Integration availability is surfaced on the infrastructure health dashboard.

---

## 12. Technology Stack Summary

| Concern | Technology | Rationale |
|---|---|---|
| Web framework | Django 4.2 LTS | Mature, security-focused, LTS support, strong ecosystem |
| REST API | Django REST Framework | Industry standard for Django REST APIs |
| Real-time (control room) | Django Channels + WebSocket | Only where push is genuinely required |
| Frontend rendering | Django Templates + HTMX | Avoids JS framework complexity; server-driven UI |
| Styling | Tailwind CSS | Utility-first, easy to maintain without a designer |
| Minimal frontend interactivity | Alpine.js | Low-weight; avoids React/Vue overhead |
| Primary database | PostgreSQL | Relational, reliable, well-understood at scale |
| Geographic data | PostGIS | Standard extension for spatial queries on PostgreSQL |
| Task queue | Celery + Redis | Proven combination for async Django workloads |
| Cache/broker | Redis | Used for both Celery broker and application cache |
| Video processing | GStreamer + FFmpeg | Industry-standard video pipeline tooling |
| Camera integration | ONVIF + RTSP | Standard protocols for IP camera integration |
| AI/CV | PyTorch + OpenCV | Flexible, well-supported inference stack |
| Object storage | MinIO (S3-compatible) | Self-hosted, S3-API compatible, encryption support |
| Containerization | Docker + Docker Compose | Reproducible environments, service isolation |
| Web server / reverse proxy | Nginx | Production-grade, TLS termination, static file serving |
| Monitoring | Prometheus + Grafana | Standard open-source infrastructure monitoring |
| Version control | Git | No alternative |

---

## 13. Key Architectural Risks

| Risk | Description | Mitigation |
|---|---|---|
| Camera protocol diversity | Many government cameras may predate ONVIF or use proprietary firmware | Extensible connector architecture; mock adapters for development; NVR integration where direct camera access is unavailable |
| Network instability | Government sites may have intermittent or low-bandwidth connections | Gateway-local buffering; event-based forwarding; substream profiles; queued sync |
| Video processing load | Live stream processing for many cameras is CPU/GPU intensive | Video Service runs independently; horizontal scaling; analytics are opt-in per camera |
| AI model accuracy | Unvalidated models in production create false alerts and erode trust | Confidence thresholds; human review mandatory; model versioning; performance monitoring |
| Data governance complexity | Evidence from government cameras has legal chain-of-custody requirements | Cryptographic hashing; write-once audit records; export controls; retention policies |
| Authorization complexity | Multiple roles, organizations, and camera ownership boundaries | Granular permission model from day one; never bolt on RBAC later |
| Secret management | Credentials for cameras, gateways, external services | Environment-based config; encrypted credential store for camera passwords |
| Scope creep | Pressure to add nationwide scale before pilot is validated | Architecture supports scale; deployment gated on acceptance criteria |

---

## 14. What This Architecture Does Not Include (Intentionally)

- **Public internet exposure of camera streams.** All streams are accessed through authenticated, token-gated endpoints.
- **Automatic biometric identification.** This is a separate restricted module requiring independent legal authorization, human review, and validation. It is not part of the initial architecture.
- **Autonomous action on AI events.** All AI-generated events are queued for human operator review.
- **Integration with any external system without explicit authorization.** Every external adapter is disabled by default.
- **Real government footage or credentials in development.** Development uses synthetic data and mock adapters only.
