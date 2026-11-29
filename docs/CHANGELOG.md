# BeeVision — Changelog

All significant changes to the BeeVision platform are recorded here.

Format: [Semantic versioning](https://semver.org/) — MAJOR.MINOR.PATCH.
Pre-implementation documentation versions use 0.x.x.

---

## [Unreleased]

Planned for Stage 2:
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
