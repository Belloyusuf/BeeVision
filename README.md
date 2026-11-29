# BeeVision

**AI-Powered CCTV Intelligence, Video Management and Security Analytics Platform**

Developed by **Beesolvix Consulting & Solutions** 
---

## Overview

BeeVision is a government-grade security operations platform providing centralised management of authorised CCTV infrastructure, AI-assisted video analytics, incident and investigation management, and legally defensible evidence chain-of-custody.

> **Restricted system.** Authorised access only.  
> This repository contains no real camera credentials, government footage, or personal data.  
> All development uses synthetic data and mock service adapters.

---

## Development Status

| Stage | Description | Status |
|---|---|---|
| Stage 1 | Technical foundation & architecture | ✅ Complete |
| Stage 2 | Project scaffold (Django, Docker, Redis, Celery) | ✅ Complete |
| Stage 3 | Core management (auth, MFA, RBAC, cameras, gateways, audit) | ✅ Complete |
| Stage 4 | Video infrastructure (connectors, streams, live view, health monitoring) | ✅ Complete |
| Stage 5 | AI analytics framework (model registry, event pipeline, review UI) | ✅ Complete |
| Stage 6 | Incidents, investigations, evidence, maps, notifications | 🔜 Planned |
| Stage 7 | Deployment, monitoring, security hardening | 🔜 Planned |
| Stage 8 | Pilot validation | 🔜 Planned |

---

## Technology Stack

- **Backend:** Python 3.11, Django 4.2 LTS, Django REST Framework, Celery, Redis
- **Frontend:** Django Templates, HTMX, Tailwind CSS
- **Database:** PostgreSQL 15 + PostGIS 3
- **Video:** GStreamer, FFmpeg, RTSP, ONVIF
- **AI/CV:** PyTorch, OpenCV (via independent AI Service)
- **Storage:** MinIO (S3-compatible)
- **Infrastructure:** Docker, Docker Compose, Nginx, Prometheus, Grafana

---

## Quick Start (Development)

```bash
# 1. Clone
git clone https://github.com/Belloyusuf/BeeVision.git
cd BeeVision

# 2. Configure environment
cp .env.example .env
# Edit .env — fill in DB_PASSWORD, MINIO_SECRET_KEY, DJANGO_SECRET_KEY,
# and CAMERA_CREDENTIAL_ENCRYPTION_KEY (see .env.example for instructions)

# 3. Start all services
docker compose up --build

# 4. Apply migrations
make migrate

# 5. Run smoke tests
make test-smoke
```

Access the platform at **http://localhost**

---

## Project Structure

```
beevision/
├── config/           Django settings, URL root, WSGI/ASGI, Celery
├── apps/             18 Django applications
│   ├── accounts/     Authentication, MFA, RBAC (8 roles, 49 permissions)
│   ├── cameras/      Camera registry & 8-state machine
│   ├── gateways/     Regional edge gateway management
│   ├── video_*/      Stream sessions, live view, recording metadata
│   ├── video_analytics/  AI model registry, event pipeline, review UI
│   ├── audit_logs/   Append-only audit records
│   └── ...           (organizations, locations, incidents, evidence, maps, ...)
├── services/         External service clients (Video, AI, Storage)
├── templates/        Django HTML templates
├── static/           Tailwind CSS, vendored JS
└── tests/            Test suite (stage2/, stage3/, stage4/, stage5/)

docs/
├── SYSTEM_ARCHITECTURE.md
├── DATABASE_DESIGN.md
├── SECURITY_ARCHITECTURE.md
├── DEVELOPMENT_ROADMAP.md
├── OPEN_QUESTIONS.md
└── ...
```

---

## Documentation

Full architecture and design documentation is in the `docs/` directory:

- [`docs/SYSTEM_ARCHITECTURE.md`](docs/SYSTEM_ARCHITECTURE.md)
- [`docs/DATABASE_DESIGN.md`](docs/DATABASE_DESIGN.md)
- [`docs/SECURITY_ARCHITECTURE.md`](docs/SECURITY_ARCHITECTURE.md)
- [`docs/DEVELOPMENT_ROADMAP.md`](docs/DEVELOPMENT_ROADMAP.md)
- [`docs/OPEN_QUESTIONS.md`](docs/OPEN_QUESTIONS.md)

---

## Security

- Camera credentials are encrypted at rest (Fernet/AES) — never stored in plaintext
- Audit records are append-only with database-level `REVOKE UPDATE, DELETE`
- MFA is mandatory for all privileged roles
- No real camera data, credentials, or personal information in this repository
- See [`docs/SECURITY_ARCHITECTURE.md`](docs/SECURITY_ARCHITECTURE.md) for the full threat model

---

## Licence

Proprietary — Beesolvix Consulting & Solutions. All rights reserved.  
Not licensed for external use or distribution without written authorisation.
