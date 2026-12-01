# BeeVision — Camera Integration Guide

**Version:** 1.0.0
**Status:** Stage 7
**Last Updated:** 2026-11-28
**Prepared by:** Beesolvix Consulting & Solutions

---

## 1. Overview

This guide explains how to integrate an authorized camera or NVR system with BeeVision. It covers:

- Supported protocols and their requirements
- The authorization workflow (required before any connection)
- Step-by-step integration procedures for ONVIF and RTSP cameras
- Gateway-based integration for remote sites
- Troubleshooting common connection issues
- Writing a new connector adapter for unsupported protocols

**Important:** No camera may be connected to BeeVision without completing the authorization workflow described in §3. Technical connectivity is not the same as legal authorization.

---

## 2. Supported Protocols

| Protocol | Coverage | Implementation |
|---|---|---|
| ONVIF Profile T | Full — streaming, PTZ detection, event subscription | `ONVIFConnector` |
| ONVIF Profile G | Partial — recording/playback metadata | `ONVIFConnector` |
| RTSP | Full — direct stream access | `RTSPConnector` |
| Proprietary NVR APIs | Requires a custom adapter | `AbstractCameraConnector` subclass |
| Mock (development) | Full — synthetic stream, no real device | `MockCameraConnector` |

### Protocol selection guidance

| Camera/NVR type | Recommended protocol | Notes |
|---|---|---|
| Modern IP cameras (2015+) | ONVIF Profile T | Most reliable; negotiate stream URI, detect PTZ |
| Older IP cameras | RTSP | Direct stream only; capabilities limited |
| NVR (all cameras behind it) | ONVIF or NVR proprietary API | Connect to NVR, enumerate cameras from it |
| DVR (analogue cameras) | DVR proprietary API | Custom adapter required |
| VMS system | VMS API or RTSP sub-streams | Contact Beesolvix for adapter development |

---

## 3. Authorization Workflow (Required Before Connection)

BeeVision enforces a strict authorization gate. Cameras pass through these states:

```
Registered → Authorization Pending → Authorized → Connected
```

**Step 1 — Register the camera**

A Technical Engineer registers the camera record in BeeVision with its metadata (manufacturer, model, location, coordinates) but **without** attempting a connection.

**Step 2 — Submit for authorization**

The Technical Engineer submits the camera for authorization review, providing the authorization reference document (permit number, written approval from DSS, etc.).

**Step 3 — Authorization approval**

A Security Administrator or Operations Supervisor with the `authorize_camera` permission reviews the submission and approves or rejects it. Approval is recorded with the approver's identity and the authorization reference.

**Step 4 — Credential entry**

After authorization, a Technical Engineer with `change_camera_credentials` permission enters the camera credentials (username, password, RTSP URL or ONVIF device URL). Credentials are encrypted at rest using Fernet/AES-256.

**Step 5 — Connection test**

The Technical Engineer triggers a connection test via the BeeVision admin. A successful test transitions the camera from `authorized` to `discovered` (first contact) then ultimately to `connected` when a stream is active.

**What is never permitted:**

- Connecting a camera that is not in `authorized` or `connected` state.
- Storing camera credentials before authorization is complete.
- Connecting cameras discovered via network scanning not in the approved inventory.

---

## 4. ONVIF Integration

### Requirements

- Camera must respond to ONVIF Device Service at `http://<ip>:<port>/onvif/device_service`
- ONVIF username and password configured on the camera
- Camera reachable from the BeeVision platform (or gateway) on the ONVIF port (default: 80 or 8080)

### Configuration in BeeVision

When entering credentials, provide:
- **Username**: ONVIF authentication username
- **Password**: ONVIF authentication password (encrypted at rest)
- **ONVIF device URL**: `http://192.168.1.100:80/onvif/device_service`
- **Primary protocol**: `onvif_t`

### ONVIF discovery notes

BeeVision does **not** use ONVIF WS-Discovery for automatic device discovery on networks. Discovery is only through the approved camera inventory. If a camera supports ONVIF, its device URL must be manually entered.

### Common ONVIF issues

| Issue | Likely cause | Resolution |
|---|---|---|
| `GetDeviceInformation` timeout | Camera on different VLAN or firewall blocking port 80/8080 | Verify network path; check firewall rules |
| Authentication failure | ONVIF credentials differ from web UI credentials | Check camera ONVIF-specific account settings |
| No media profiles returned | Camera firmware too old for Profile T | Try RTSP connector instead |
| PTZ commands fail | Camera has PTZ service but model is not fully supported | Report to Beesolvix for connector update |

---

## 5. RTSP Integration

### Requirements

- Camera exposes an RTSP stream on port 554 (default)
- TCP port 554 is reachable from BeeVision (or gateway)
- Stream path is known (e.g. `/stream1`, `/live/ch01`)

### Configuration in BeeVision

When entering credentials, provide:
- **Username**: RTSP authentication username
- **Password**: RTSP authentication password
- **RTSP URL**: Base URL without credentials — `rtsp://192.168.1.100:554/stream1`
  - **Never** include credentials in the URL field — BeeVision embeds them securely
- **Primary protocol**: `rtsp`

### Finding the RTSP URL

Most manufacturers publish their RTSP URL format in the camera manual. Common patterns:

| Manufacturer | RTSP URL pattern |
|---|---|
| Hikvision | `rtsp://<ip>:554/Streaming/Channels/101` |
| Dahua | `rtsp://<ip>:554/cam/realmonitor?channel=1&subtype=0` |
| Axis | `rtsp://<ip>/axis-media/media.amp` |
| Generic ONVIF | Query `GetStreamUri` via the ONVIF connector |

If the URL pattern is unknown, the ONVIF connector can discover it automatically for ONVIF-capable cameras.

---

## 6. Gateway-Based Integration

For cameras at remote sites with limited WAN connectivity:

```
Remote Site                              Central BeeVision
─────────────                            ────────────────
Cameras ──RTSP──► Gateway               Web App
Cameras ──ONVIF──► (edge node)  ──TLS──► API
                   ↑                     ↓
              Local buffer          Prometheus
         (survives WAN outage)       Grafana
```

### Provisioning a gateway

```bash
# In BeeVision admin or via API:
# 1. Register the gateway (organization, location, name)
# 2. Record the one-time plaintext token shown at registration
# 3. Configure the gateway software with:
#    BEEVISION_API_URL=https://beevision.yourdomain.gov.ng
#    GATEWAY_CODE=GW-ABJ-01
#    GATEWAY_TOKEN=<plaintext-token-from-step-2>
```

The gateway sends heartbeats every 30 seconds and reports camera status changes in real time. During WAN outages it buffers events locally and replays them when connectivity resumes.

### Bandwidth planning for gateways

| Scenario | Bandwidth per camera |
|---|---|
| Full 1080p H.264 main stream | ~2 Mbps continuous |
| Sub-stream 480p | ~0.5 Mbps continuous |
| Event-based retrieval (AI triggers only) | <0.1 Mbps average |

For constrained links, configure the gateway to forward sub-streams for live view and trigger full-resolution clip retrieval on events only.

---

## 7. Writing a New Connector

When a camera or NVR uses a proprietary API not supported by ONVIF or RTSP, a custom connector adapter is required.

### Minimum implementation

```python
# beevision/apps/camera_connectors/my_vendor_connector.py

from .base import (
    AbstractCameraConnector, CameraCapabilities,
    ConnectionTestResult, HealthCheckResult,
)

class MyVendorConnector(AbstractCameraConnector):

    protocol = "my_vendor"       # Must match a CameraProtocol value
    display_name = "My Vendor"

    def test_connection(self, camera_id, credential) -> ConnectionTestResult:
        # Use credential.username, credential.get_password()
        # Return ConnectionTestResult(success=True/False, ...)
        ...

    def get_stream_url(self, camera_id, credential, profile_token="main") -> str | None:
        # Return RTSP URL without embedded credentials
        # BeeVision embeds credentials when needed
        ...

    def get_capabilities(self, camera_id, credential) -> CameraCapabilities:
        ...

    def health_check(self, camera_id, credential) -> HealthCheckResult:
        # Must complete in < 5 seconds
        ...
```

### Register the connector

```python
# beevision/apps/camera_connectors/factory.py
CONNECTOR_REGISTRY["my_vendor"] = MyVendorConnector
```

### Add the protocol to CameraProtocol choices

```python
# beevision/apps/cameras/models.py  → CameraProtocol
MY_VENDOR = "my_vendor", _("My Vendor")
```

Create a migration for the new choice value.

### Rules for all connectors

- Never store or log credential plaintext anywhere.
- Never make network calls that are not targeted at the specific camera.
- Fail gracefully: return `ConnectionTestResult(success=False, error=...)` on failure, never raise.
- Health checks must complete in < 5 seconds.
- Label all mock/stub methods clearly — never deploy a mock as production.

---

## 8. Health Monitoring

BeeVision runs a Celery beat task every 60 seconds that health-checks all cameras in `authorized` or `connected` state:

```
camera_connectors.run_health_checks  (60s interval)
├── For each authorized/connected camera:
│   ├── Get credentials (skip if none)
│   ├── Run connector.health_check()
│   ├── Record CameraHealthCheck
│   └── If offline → transition state + dispatch notification
└── Report summary to log
```

Health check records are retained for 90 days and pruned by `camera_connectors.prune_health_checks` (daily).

**Monitoring the health task**: in Grafana → BeeVision Cameras dashboard → "Health Check Cycle Duration".

---

## 9. Camera Authorization Reference Formats

Authorization references should follow the format agreed with DSS. Suggested format:

```
<AGENCY>/<DIRECTORATE>/<YEAR>/<SEQUENTIAL-NUMBER>
Example: DSS/TSD/2026/0042
```

This reference links the BeeVision camera record to the physical authorization document held by the DSS document management system. Never complete the authorization workflow without a valid reference.
