# BeeVision — Infrastructure Requirements

**Version:** 0.1.0 (Pre-implementation)
**Status:** Stage 1 — Technical Foundation
**Date:** 2026-11-28
**Prepared by:** Beesolvix Consulting & Solutions

All capacity figures in this document are **estimates based on stated assumptions**. None are guaranteed until measured under real-world load during the pilot. Every figure states its assumptions explicitly.

---

## 1. Deployment Environments

| Environment | Purpose | Location |
|---|---|---|
| Development | Local developer machines; `docker compose up` | Developer workstations |
| Staging | Pre-production integration and security testing | Dedicated server or VM, isolated from production |
| Pilot | First authorized operational deployment | DSS-approved facility (TBD-Q) |
| Production | Live operational environment post-pilot | DSS-approved data centre or facility (TBD-Q) |

Staging and production are always separate environments with separate credentials, secrets, and databases.

---

## 2. Central Platform — Server Requirements

### 2.1 Pilot Deployment Sizing

The following is a **minimum viable pilot configuration** assuming:
- Up to 50 authorized, connected cameras
- Up to 20 concurrent operators (web UI + live viewing)
- Up to 10 cameras with active AI analytics
- 30-day video metadata retention
- 90-day evidence retention
- 7-day health-check data retention

This is an initial estimate. It must be validated during load testing before the pilot acceptance phase.

#### Application Server (runs Django, Celery, Nginx)

| Component | Minimum | Recommended |
|---|---|---|
| CPU | 8 vCPU | 16 vCPU |
| RAM | 16 GB | 32 GB |
| OS Disk | 50 GB SSD | 100 GB SSD |
| OS | Ubuntu 22.04 LTS or RHEL 8+ | Ubuntu 22.04 LTS |
| Network | 1 Gbps | 10 Gbps |

#### Database Server (PostgreSQL + PostGIS)

| Component | Minimum | Recommended |
|---|---|---|
| CPU | 8 vCPU | 16 vCPU |
| RAM | 16 GB | 32 GB |
| Data Disk | 500 GB NVMe SSD | 1 TB NVMe SSD (RAID 10) |
| WAL / Backup Disk | 1 TB | 2 TB |
| OS | Ubuntu 22.04 LTS | Ubuntu 22.04 LTS |
| Network | 1 Gbps (isolated DB network) | 10 Gbps |

#### Video Service Server (GStreamer, FFmpeg, stream management)

| Component | Minimum | Recommended |
|---|---|---|
| CPU | 16 vCPU | 32 vCPU |
| RAM | 32 GB | 64 GB |
| OS Disk | 50 GB SSD | 100 GB SSD |
| Transcoding buffer | 500 GB fast SSD | 1 TB NVMe SSD |
| Network | 1 Gbps | 10 Gbps (stream traffic is bandwidth-intensive) |

> **Bandwidth note:** A single 1080p H.264 stream at 2 Mbps means 50 cameras ≈ 100 Mbps inbound to the video service. 10 Gbps network is strongly recommended even at pilot scale to leave headroom.

#### AI Analytics Server (PyTorch inference)

| Component | Minimum (CPU-only) | Recommended (GPU) |
|---|---|---|
| CPU | 16 vCPU | 16 vCPU |
| RAM | 32 GB | 64 GB |
| GPU | None | NVIDIA GPU, min 8 GB VRAM (RTX 3080 / A4000 class) |
| OS Disk | 100 GB SSD | 200 GB SSD (model artifacts) |
| Network | 1 Gbps | 10 Gbps |

> **GPU note:** CPU-only inference is usable for the pilot at ≤10 cameras with analytics active. GPU acceleration becomes necessary beyond that. Do not claim AI throughput until measured.

#### Object Storage (MinIO, evidence and video clips)

| Component | Minimum | Recommended |
|---|---|---|
| CPU | 4 vCPU | 8 vCPU |
| RAM | 8 GB | 16 GB |
| Storage | 10 TB raw (see §4 for calculation) | 20 TB raw (RAID 6 or erasure-coded) |
| Network | 1 Gbps | 10 Gbps |

#### Redis Server

| Component | Minimum |
|---|---|
| CPU | 2 vCPU |
| RAM | 4 GB (data entirely in-memory) |
| OS Disk | 50 GB SSD |

#### Monitoring Server (Prometheus + Grafana)

| Component | Minimum |
|---|---|
| CPU | 4 vCPU |
| RAM | 8 GB |
| Metrics Disk | 200 GB SSD (12-month metrics retention) |

---

### 2.2 Summary: Minimum Pilot Server Count

| Server Role | Quantity | Can be co-located? |
|---|---|---|
| Application (Django + Celery + Nginx) | 1 | Yes, with video service if >32 vCPU available |
| Database (PostgreSQL) | 1 (+ 1 replica strongly recommended) | No — isolated |
| Video Service | 1 | Yes, with app if bandwidth allows |
| AI Analytics | 1 | No — GPU workloads should not share OS with web app |
| Object Storage (MinIO) | 1 (3-node erasure-coding for production) | No — dedicated disks |
| Redis | 1 | Can share app server in dev/staging; dedicated in production |
| Monitoring | 1 | Can share app server in dev/staging |

**Minimum distinct servers for a secure pilot:** 4 (App, DB, Video+AI, Storage+Monitoring)
**Recommended for production-grade pilot:** 7 (all isolated)

---

## 3. Regional Gateway Requirements

Each regional edge gateway node:

| Component | Specification |
|---|---|
| CPU | 4–8 vCPU (depending on camera count) |
| RAM | 8–16 GB |
| Local Storage | 500 GB–2 TB SSD (stream buffer + local recordings) |
| OS | Ubuntu 22.04 LTS |
| Network interfaces | Minimum 2 (LAN for cameras, WAN for central connectivity) |
| Connectivity | Fibre / 4G / 5G depending on site; minimum 10 Mbps per active camera stream |

**Per-gateway camera capacity estimate (assumptions: 1080p H.264 @ 2 Mbps per camera, 8-core CPU):**

| Config | Approximate Camera Count |
|---|---|
| Gateway (no local transcoding) | 20–50 (stream forwarding only) |
| Gateway (with local transcoding) | 10–20 |
| Gateway (with local AI analytics) | 5–10 (CPU-only) |

These are estimates. Actual capacity depends on stream bitrate, codec, and concurrent viewing load. Measure during pilot.

---

## 4. Storage Capacity Planning

### 4.1 Video Storage Formula

```
Daily storage per camera (GB) =
    bitrate_mbps × 60 × 60 × recording_hours_per_day × 0.125  [MB to GB conversion: /8]

Example:
    1080p H.264 @ 2 Mbps, 24-hour recording:
    = 2 × 3600 × 24 × 0.125 / 1024
    = 21.1 GB per camera per day
```

### 4.2 Storage Estimates by Profile

| Profile | Resolution | Codec | Bitrate | 24h/camera | 30d/camera | 50 cameras × 30d |
|---|---|---|---|---|---|---|
| Low (substream) | 480p | H.264 | 0.5 Mbps | 5.3 GB | 159 GB | 7.8 TB |
| Medium | 720p | H.264 | 1 Mbps | 10.5 GB | 315 GB | 15.4 TB |
| Standard | 1080p | H.264 | 2 Mbps | 21.1 GB | 633 GB | 30.9 TB |
| High | 1080p | H.265 | 1 Mbps | 10.5 GB | 315 GB | 15.4 TB |

**Assumptions for all estimates:**
- 24-hour continuous recording (reduce proportionally for scheduled recording)
- No redundancy overhead included; add 50% for RAID/erasure coding
- No motion-detection-based recording optimization applied

**Pilot storage recommendation (50 cameras, standard 1080p H.264, 30d, +50% redundancy overhead):**
≈ **46 TB raw** — round to 50 TB provisioned.

Evidence and AI event thumbnails are additional; allocate a separate 2–5 TB pool.

### 4.3 Storage Tiers

| Tier | Contents | Access Pattern | Technology |
|---|---|---|---|
| Hot | Active stream buffers, recent recordings (0–7 days) | Frequent | NVMe SSD |
| Warm | Recent recordings (7–90 days) | Occasional | HDD or cost-effective SSD |
| Cold | Evidence, archived recordings (>90 days) | Rare | Object store cold tier or tape |

Storage tier movement is managed by Celery-scheduled retention jobs.

---

## 5. Network Requirements

### 5.1 Central Platform Bandwidth

| Traffic Type | Estimate | Notes |
|---|---|---|
| Inbound stream from cameras/gateways | 2 Mbps × camera count | 50 cameras @ 2 Mbps = 100 Mbps |
| Operator live viewing | 2–4 Mbps per concurrent viewer | 20 operators = 40–80 Mbps |
| Gateway sync/heartbeat | Negligible | <1 Mbps per gateway |
| AI frame forwarding (internal) | 10–50 Mbps | Depends on analytics camera count |
| Evidence upload/download | Burst 100–500 Mbps | Storage network |

**Recommended minimum external uplink for central platform:** 1 Gbps
**Recommended internal/storage network:** 10 Gbps

### 5.2 Gateway-to-Central Connectivity

| Camera Count | Stream bitrate | Minimum WAN Link |
|---|---|---|
| 10 cameras | 2 Mbps each | 25 Mbps (20 stream + headroom) |
| 25 cameras | 2 Mbps each | 60 Mbps |
| 50 cameras | 2 Mbps each | 110 Mbps |

If forwarding substreams only: divide by 4–8.

### 5.3 Network Segmentation (Production)

```
 ┌─────────────────────────────────────────────────────────────┐
 │  DMZ (Nginx, TLS termination)                               │
 └───────────────────────┬─────────────────────────────────────┘
                         │  Firewall
 ┌───────────────────────▼─────────────────────────────────────┐
 │  Application Network (Django, Celery, Video, AI)            │
 └───────────────────────┬─────────────────────────────────────┘
                         │  Firewall
 ┌───────────────────────▼─────────────────────────────────────┐
 │  Data Network (PostgreSQL, Redis, MinIO)                    │
 │  — No direct external access                                │
 └─────────────────────────────────────────────────────────────┘
                         │  VPN/TLS
 ┌───────────────────────▼─────────────────────────────────────┐
 │  Regional Gateway Network (gateways → central platform API) │
 └─────────────────────────────────────────────────────────────┘
                         │  RTSPS / RTSP (authorized ranges only)
 ┌───────────────────────▼─────────────────────────────────────┐
 │  Camera Network (authorized cameras, NVRs)                  │
 │  — Isolated from public internet                            │
 └─────────────────────────────────────────────────────────────┘
```

---

## 6. Software and OS Requirements

| Component | Version | Notes |
|---|---|---|
| OS | Ubuntu 22.04 LTS | RHEL 8+ acceptable; long-term support mandatory |
| Docker Engine | 24.x+ | Pinned in deployment docs |
| Docker Compose | v2.x (plugin) | Not standalone v1 |
| Python | 3.11.x | In container; not system Python |
| PostgreSQL | 15.x | With PostGIS 3.3+ |
| Redis | 7.x | |
| Nginx | 1.24.x | |
| GStreamer | 1.22.x | |
| FFmpeg | 6.x | |
| MinIO | RELEASE.2024-01-01 or newer pinned | Pinned to a specific release |
| Prometheus | 2.49.x | |
| Grafana | 10.x | |

---

## 7. Backup and Recovery Requirements

| Item | Requirement |
|---|---|
| PostgreSQL backups | Continuous WAL archiving; daily `pg_dump`; test restore weekly |
| Backup storage | Separate physical location from primary (TBD-Q: DSS off-site arrangements) |
| Backup encryption | All backup files encrypted at rest |
| RPO (Recovery Point Objective) | ≤ 15 minutes via WAL archiving (pilot target) |
| RTO (Recovery Time Objective) | ≤ 4 hours (pilot target; to be confirmed as SLA with DSS) |
| Evidence preservation | Evidence object storage replicated to secondary location before evidence is exportable |
| Recovery test schedule | Monthly restore test in staging; documented results |

---

## 8. Monitoring and Alerting

### 8.1 Prometheus Metrics Required from Each Service

| Service | Key Metrics |
|---|---|
| Django / Gunicorn | Request rate, error rate (4xx/5xx), response latency (P50/P95/P99), active sessions |
| Celery | Queue depth per queue, task success/failure rate, task latency |
| PostgreSQL | Active connections, query latency, replication lag, disk I/O |
| Redis | Memory usage, eviction rate, command rate |
| Video Service | Active streams, stream health failures, reconnect attempts, buffer utilization |
| AI Service | Inference queue depth, events/second, model error rate |
| MinIO | Storage utilization, request rate, error rate |
| Gateway (each) | Heartbeat age, camera count online/offline, sync queue depth |
| OS/host | CPU, memory, disk I/O, network I/O, disk space |

### 8.2 Alert Thresholds (Defaults, Configurable)

| Alert | Condition |
|---|---|
| Camera offline | Last heartbeat > 5 min |
| Gateway disconnected | Last heartbeat > 2 min |
| Stream failure rate | > 10% of active streams failed in 5 min |
| Disk space warning | > 80% used on any data volume |
| Disk space critical | > 90% used |
| DB connection pool | > 80% of max_connections consumed |
| Celery queue depth | > 500 pending tasks in any queue for > 5 min |
| Evidence integrity failure | Any occurrence (zero-tolerance alert) |
| Audit log write failure | Any occurrence |
| Application error rate | > 1% 5xx responses over 1 min |

---

## 9. Development Environment Requirements

A developer must be able to run the full platform on a local workstation using `docker compose up`.

| Component | Minimum Dev Machine Spec |
|---|---|
| CPU | 8-core (Intel/AMD or Apple Silicon) |
| RAM | 16 GB (32 GB recommended) |
| Disk | 50 GB free SSD space |
| OS | Ubuntu 22.04+, macOS 13+, Windows 11 + WSL2 |
| Docker | Docker Desktop 4.x or Docker Engine 24.x |
| Internet access | Required for initial image pull and package install |

The development `docker-compose.yml` runs: PostgreSQL+PostGIS, Redis, Django (dev server), Celery worker, Nginx, MinIO, mock Video Service, mock AI Service. Prometheus/Grafana are optional in development.

---

## 10. Infrastructure Assumptions and Open Items

| # | Item | Current assumption | Needs confirmation |
|---|---|---|---|
| I-01 | Server provisioning | Beesolvix provisions pilot servers | DSS data centre policy, physical access |
| I-02 | Data centre location | Nigeria (Abuja) | DSS decision |
| I-03 | Network provider | DSS internal network + leased lines | DSS networking team |
| I-04 | TLS certificates | Let's Encrypt for internet-facing; internal CA for services | DSS PKI policy |
| I-05 | Secrets management | Env vars for pilot; HashiCorp Vault for production | Budget and DSS policy |
| I-06 | Off-site backup location | Separate DSS facility | DSS decision |
| I-07 | GPU availability for AI | Not confirmed | DSS hardware procurement |
| I-08 | Existing NVR/VMS systems | Unknown manufacturer/model | DSS camera inventory handover |
| I-09 | Gateway connectivity | Assumes dedicated WAN links; not 3G fallback as primary | DSS site survey |
| I-10 | Compliance audits | Nigerian data protection regulation compliance | Legal review (TBD-Q) |
