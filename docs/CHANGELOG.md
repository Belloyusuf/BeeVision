# BeeVision — Changelog

All significant changes to the BeeVision platform are recorded here.

Format: [Semantic versioning](https://semver.org/) — MAJOR.MINOR.PATCH.
Pre-implementation documentation versions use 0.x.x.

---

## [Unreleased]

Planned for Stage 8:
- Pilot deployment to authorized test environment
- Real-world camera connection testing
- Performance measurement under live load
- Pilot acceptance criteria validation

---

## [0.7.0] — 2026-11-28

### Stage 7 — Deployment, Monitoring, Security Hardening

#### Added
- `docker/Dockerfile.prod` — multi-stage production image, non-root user, collectstatic at build
- `docker-compose.prod.yml` — 10-service production stack with resource limits, TLS cert mounts, WAL archive volume
- `docker/nginx/nginx.prod.conf` — TLS 1.2/1.3, HSTS preload, rate limiting (3 zones), /metrics blocked externally
- `docker/postgres/postgresql.conf` — WAL archiving, slow query logging, shared_buffers tuning
- `docker/postgres/pg_hba.conf` — Docker network only, no external access
- `scripts/deploy.sh` — 7-step deployment: preflight, build, migrate, collectstatic, rolling restart, smoke test, rollback on failure
- `scripts/smoke_test.sh` — 8-check post-deployment verification
- `scripts/check_deployment.sh` — deployment status and history
- `scripts/backup.sh` — daily pg_dump + AES-256 encryption + MinIO sync + off-site rsync
- `scripts/restore.sh` — DESTRUCTIVE restore with RESTORE confirmation + dry-run mode
- `scripts/verify_backup.sh` — non-destructive backup verification via temporary PostgreSQL container
- `scripts/security_check.sh` — bandit + pip-audit + ruff + Django deploy check
- `docker/cron/beevision-cron` — daily backup, monthly verification, log rotation
- `docker/prometheus/prometheus.yml` — scrape configs for all services
- `docker/prometheus/alerts.yml` — 16 alert rules across 5 groups
- `docker/grafana/` — Grafana provisioning + 3 dashboards (overview, cameras, security)
- `.bandit` — SAST configuration
- `.semgrep.yml` — 7 BeeVision-specific security rules
- `.github/workflows/ci.yml` — 5-job CI pipeline (lint, typecheck, security, test, Docker build)
- `docs/DEPLOYMENT_GUIDE.md` — step-by-step first-time and subsequent deployment
- `docs/TESTING_STRATEGY.md` — test philosophy, categories, security-critical tests list
- `docs/CAMERA_INTEGRATION_GUIDE.md` — ONVIF, RTSP, gateway, custom connector guide
- `docs/runbooks/` — 5 runbooks: web_down, celery_down, db_down, disk_critical, evidence_integrity, high_error_rate
- Makefile targets: deploy, rollback, smoke-test, backup, restore, security-check, sast, semgrep

---

## [0.6.0] — 2026-11-28

### Stage 6 — Incidents, Investigations, Evidence, Maps, Notifications
(see git history for full details)

---

## [0.5.0] — 2026-11-28

### Stage 5 — AI Analytics Framework
(see git history for full details)

---

## [0.4.0] — 2026-11-28

### Stage 4 — Video Infrastructure
(see git history for full details)

---

## [0.3.0] — 2026-11-28

### Stage 3 — Core Management System
(see git history for full details)

---

## [0.2.0] — 2026-11-28

### Stage 2 — Project Foundation
(see git history for full details)

---

## [0.1.0] — 2026-11-28

### Stage 1 — Technical Foundation
(see initial commit for full details)

---

## Planned for Stage 2:
- Django project scaffold
- Docker Compose environment
- PostgreSQL + PostGIS base migration
- Custom User model
- Celery + Redis wiring
- Base templates + Tailwind pipeline
- Health check endpoint
- Prometheus metrics endpoint

---

## [0.1.0] — 2026-11-28

### Added
- `docs/PROJECT_OVERVIEW.md` — Project identity, scope, stakeholders, deployment model, constraints, phase summary
- `docs/SYSTEM_ARCHITECTURE.md` — Four-layer architecture (cameras, gateways, central platform, integrations), Django app structure (18 apps), service interaction patterns, camera state machine, technology stack rationale, key architectural risks
- `docs/SOFTWARE_REQUIREMENTS_SPECIFICATION.md` — Functional requirements for all 12 modules with IDs and priorities, granular permission model, 15 non-functional requirements, capacity assumptions, Stage 2 acceptance criteria
- `docs/DATABASE_DESIGN.md` — Entity design for all 14 modules, column-level definitions with types and indexes, ER summary, integrity enforcement rules, migration strategy, 5 open design decisions
- `docs/SECURITY_ARCHITECTURE.md` — Threat model (6 actors, 12 scenarios), network/perimeter design, authentication controls, RBAC model, data encryption, Django security configuration, rate limiting, audit triggers (40+), security testing requirements, 7 hard architectural constraints
- `docs/INFRASTRUCTURE_REQUIREMENTS.md` — Pilot server specifications, storage capacity calculations with explicit assumptions, network bandwidth estimates, storage tiers, network segmentation, software versions, backup/recovery targets (RPO 15 min, RTO 4 h), Prometheus alert thresholds, development machine requirements, 10 infrastructure open items
- `docs/DEVELOPMENT_ROADMAP.md` — 8 development stages with per-stage milestones, effort estimates (20–27 developer-weeks to pilot), acceptance criteria, pilot measurement targets, cross-cutting engineering rules, dependency and risk register (R-01 to R-10)
- `docs/OPEN_QUESTIONS.md` — 44 questions across 8 sections (governance, org structure, cameras, video, AI, evidence, infrastructure, integrations), with priority, blocking milestone, and owner
- `docs/CHANGELOG.md` — This document

### Status
Stage 1 — Technical Foundation complete. Awaiting Beesolvix founder and DSS technical team review before Stage 2 begins.

### Notes
- No application code written in this version. This version represents the complete engineering foundation.
- All design decisions are documented with explicit assumptions.
- Open questions requiring DSS resolution are enumerated in `OPEN_QUESTIONS.md`.
- No real camera credentials, government footage, or personal data exists in the repository.
