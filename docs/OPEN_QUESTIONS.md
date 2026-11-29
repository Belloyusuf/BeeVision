# BeeVision — Open Questions

**Version:** 0.1.0 (Pre-implementation)
**Status:** Stage 1 — Technical Foundation
**Date:** 2026-11-28
**Prepared by:** Beesolvix Consulting & Solutions

This document tracks every question that must be answered before specific implementation work can proceed. It is a living document — questions are added, updated, and closed throughout the project.

**How to use this document:**
- Every question has an ID, priority, the milestone it blocks, an owner, and a status.
- Questions marked **BLOCKS** must be resolved before that milestone starts.
- Questions marked **INFORMS** can be answered during the milestone but affect design decisions.
- **Status:** `Open` → `In Discussion` → `Resolved` → `Deferred`

---

## Priority Legend

| Priority | Meaning |
|---|---|
| P1 — Critical | Blocks a core architectural decision; must be resolved before Stage 2 begins |
| P2 — High | Blocks a specific milestone; must be resolved before that stage begins |
| P3 — Medium | Informs design; can be resolved during the milestone with an agreed default |
| P4 — Low | Nice to have; can be deferred to a later stage |

---

## Section A — Governance & Authorization

| ID | Question | Priority | Blocks | Owner | Status |
|---|---|---|---|---|---|
| Q-A01 | What is the formal authorization process for integrating a new camera or NVR into BeeVision? Who signs off? What documentation is produced? | P1 | Stage 3 (FR-CAM-07) | DSS Technical Lead | Open |
| Q-A02 | Who within the DSS has authority to approve an Investigator accessing a specific camera's recordings for a specific case? Is this a written authorization, a system workflow, or both? | P1 | Stage 6 | DSS Technical Lead | Open |
| Q-A03 | Is there a formal data classification framework within the DSS that BeeVision evidence and recordings must be classified under? | P2 | Stage 6 | DSS Technical Lead | Open |
| Q-A04 | What Nigerian law or regulation governs the retention, access, and disposal of CCTV recordings and digital evidence collected by DSS? Who is the legal authority to confirm this? | P2 | Stage 6 | Beesolvix Legal / DSS Counsel | Open |
| Q-A05 | Is biometric identification (e.g., face recognition) within scope for any phase of this project? If so, what independent legal authorization, oversight framework, and human review process applies? | P1 | Stage 5 | DSS + Beesolvix Legal | Open |
| Q-A06 | Does the NDPR (Nigeria Data Protection Regulation) or successor legislation apply to this platform? Has a Privacy Impact Assessment been initiated? | P2 | Stage 7 | Beesolvix Legal / DSS Counsel | Open |
| Q-A07 | What is the incident response notification obligation if the platform suffers a security breach involving personal data or sensitive footage? | P2 | Stage 7 | DSS + Beesolvix Legal | Open |

---

## Section B — Organizational Structure & Roles

| ID | Question | Priority | Blocks | Owner | Status |
|---|---|---|---|---|---|
| Q-B01 | What is the DSS organizational hierarchy for the purpose of scoping camera and incident access? (National → Zonal → State → Directorate → Unit?) | P1 | Stage 3 | DSS Technical Lead | Open |
| Q-B02 | Should the 8 proposed roles map 1:1 to DSS rank or position, or are they platform-functional roles that can be assigned to any rank? | P1 | Stage 3 | DSS Technical Lead | Open |
| Q-B03 | Will multiple organizations (e.g., Police, FRSC, NCS) eventually integrate into the same BeeVision instance? If so, how should cross-organization camera access be governed? | P2 | Stage 3 | DSS + Beesolvix | Open |
| Q-B04 | What is the case reference number format used by DSS investigations? Should BeeVision generate its own reference or inherit from an existing case management system? | P3 | Stage 6 (DB-D2) | DSS Technical Lead | Open |
| Q-B05 | Is there an existing directory service (Active Directory, LDAP) that BeeVision should integrate with for user provisioning? Or will BeeVision manage its own user accounts? | P2 | Stage 3 | DSS IT | Open |

---

## Section C — Camera Infrastructure

| ID | Question | Priority | Blocks | Owner | Status |
|---|---|---|---|---|---|
| Q-C01 | Can Beesolvix receive a full inventory of existing DSS-authorized cameras with: manufacturer, model, firmware version, protocol support, location, network reachability status? | P1 | Stage 4 | DSS Technical Lead | Open |
| Q-C02 | What CCTV manufacturers and models are currently deployed in the DSS pilot locations? Do any of them support ONVIF? | P2 | Stage 4 | DSS Technical Lead | Open |
| Q-C03 | Are cameras connected directly to the network or through NVRs/DVRs? What NVR models are deployed? | P2 | Stage 4 | DSS Technical Lead | Open |
| Q-C04 | What is the existing recording infrastructure? Do NVRs have accessible playback APIs, or is playback only via physical local access? | P2 | Stage 4 | DSS Technical Lead | Open |
| Q-C05 | Are any cameras currently exposed to the internet (without VPN/firewall)? If so, this is an immediate security risk that must be remediated before BeeVision integration, not after. | P1 | Stage 4 | DSS IT Security | Open |
| Q-C06 | What network connectivity exists between camera locations and the central platform? Dedicated fibre? Leased lines? 4G? Shared corporate WAN? | P2 | Stage 4, Stage 7 | DSS Networking | Open |
| Q-C07 | For cameras on sites with intermittent connectivity: what is the maximum acceptable buffering period on a gateway before footage is considered lost? | P3 | Stage 4 | DSS Operations | Open |
| Q-C08 | Will BeeVision need to manage PTZ (pan-tilt-zoom) control for any cameras? If so, which camera models and who is authorized to control them? | P3 | Stage 4 | DSS Technical Lead | Open |

---

## Section D — Video & Stream Management

| ID | Question | Priority | Blocks | Owner | Status |
|---|---|---|---|---|---|
| Q-D01 | What stream resolution and frame rate is required for live monitoring vs recording? (affects bandwidth and storage planning) | P2 | Stage 4 | DSS Operations | Open |
| Q-D02 | Is there a maximum acceptable live stream latency requirement for operational use? (3 seconds is the current target — is this acceptable or does real-time PTZ control require lower?) | P2 | Stage 4 | DSS Operations | Open |
| Q-D03 | Should recordings be stored on the central platform, on NVRs at each site, or both? Who owns the retrieval workflow? | P2 | Stage 4 | DSS Technical Lead | Open |
| Q-D04 | What is the required recording retention period by default, and does it vary by camera type or location? | P2 | Stage 6 | DSS + Legal | Open |
| Q-D05 | Is there a requirement for continuous 24/7 recording, motion-triggered recording, or schedule-based recording? | P2 | Stage 4 | DSS Operations | Open |

---

## Section E — AI Analytics

| ID | Question | Priority | Blocks | Owner | Status |
|---|---|---|---|---|---|
| Q-E01 | Which AI analytics capabilities are highest priority for the pilot? (Motion detection, person detection, vehicle detection, intrusion detection — ranked by operational need) | P2 | Stage 5 | DSS Operations | Open |
| Q-E02 | What confidence threshold is operationally acceptable before an AI event requires human review? (This affects false positive rate and operator workload.) | P2 | Stage 5 | DSS Operations + Beesolvix AI | Open |
| Q-E03 | Will GPU hardware be available for the pilot AI server? If not, CPU inference will limit the number of cameras with active analytics. | P2 | Stage 5 | DSS IT / Beesolvix | Open |
| Q-E04 | Are there specific restricted zones or lines (for intrusion/crossing detection) that need to be pre-configured for pilot cameras? Who defines these? | P3 | Stage 5 | DSS Operations | Open |
| Q-E05 | Should vehicle license plate recognition be in scope? If so, this requires a separate model, separate legal authorization, and careful handling of plate data. | P2 | Stage 5 | DSS + Legal | Open |

---

## Section F — Evidence & Investigations

| ID | Question | Priority | Blocks | Owner | Status |
|---|---|---|---|---|---|
| Q-F01 | What evidence retention periods apply per evidence class (active case, closed case, standard)? Who has authority to delete evidence? | P2 | Stage 6 | DSS + Legal | Open |
| Q-F02 | Is there an existing DSS evidence management system that BeeVision evidence records must cross-reference or integrate with? | P2 | Stage 6 | DSS Technical Lead | Open |
| Q-F03 | What export formats are required for evidence delivered to prosecutors or other agencies? (MP4, AVI, with or without chain-of-custody document) | P3 | Stage 6 | DSS Investigators | Open |
| Q-F04 | Is a physical chain-of-custody document (PDF certificate) required alongside digital evidence exports? What fields must it contain? | P3 | Stage 6 | DSS + Legal | Open |
| Q-F05 | What is the dual-authorization procedure for evidence deletion? Who are the two authorized parties (by role)? | P2 | Stage 6 | DSS + Legal | Open |

---

## Section G — Infrastructure & Security

| ID | Question | Priority | Blocks | Owner | Status |
|---|---|---|---|---|---|
| Q-G01 | Where will the pilot servers be physically located? DSS data centre? A leased facility? Cloud? | P1 | Stage 7 | DSS + Beesolvix | Open |
| Q-G02 | Does DSS operate a PKI or internal CA? Should service-to-service TLS use DSS-issued certificates? | P2 | Stage 7 | DSS IT Security | Open |
| Q-G03 | Will a secrets manager (HashiCorp Vault or equivalent) be available for production, or should BeeVision use environment-variable-based secrets for the pilot? | P2 | Stage 7 | DSS IT / Beesolvix | Open |
| Q-G04 | What is the agreed incident response protocol if BeeVision itself is compromised? Who is notified, in what timeframe, and through what channel? | P2 | Stage 7 | DSS Security + Beesolvix | Open |
| Q-G05 | Is there an off-site backup location available within DSS facilities, or will Beesolvix arrange off-site backup storage? | P2 | Stage 7 | DSS IT | Open |
| Q-G06 | Has a formal penetration test been budgeted and an authorized tester identified? This must happen before pilot go-live. | P2 | Stage 7 | DSS + Beesolvix | Open |
| Q-G07 | What is the DSS formal SLA requirement for platform availability during operational hours? (Current default assumption: 99.5%) | P3 | Stage 8 | DSS Operations | Open |
| Q-G08 | Will BeeVision be subject to any government IT security standard (e.g., ISO 27001, NIST, or a Nigerian government ICTS security baseline)? | P2 | Stage 7 | DSS IT Security | Open |
| Q-G09 | Is there an existing SIEM or security monitoring system that BeeVision audit events should be forwarded to? | P3 | Stage 7 | DSS IT Security | Open |

---

## Section H — Notifications & External Integrations

| ID | Question | Priority | Blocks | Owner | Status |
|---|---|---|---|---|---|
| Q-H01 | What notification channels are required? In-app is baseline. Is email to official government accounts acceptable? Is SMS required? | P2 | Stage 6 | DSS Operations | Open |
| Q-H02 | If SMS is required: what SMS gateway or provider is approved for government use in Nigeria? | P3 | Stage 6 | DSS IT | Open |
| Q-H03 | Is integration with the NIMC NIN verification service within scope? If so, has the DSS obtained a formal API agreement with NIMC? | P2 | Stage 6 | DSS + Legal | Open |
| Q-H04 | What mapping tile provider is approved for use on a government security platform? Can OpenStreetMap tiles be used (self-hosted), or is there a preferred government GIS service? | P2 | Stage 4 | DSS IT | Open |

---

## Resolved Questions

*(None yet — this section is populated as questions are answered.)*

---

## Questions Added During Development

*(This section grows as implementation surfaces new unknowns.)*

---

## Review Schedule

Open Questions must be reviewed:
- At the **start of every milestone** — resolve what is needed for that stage; flag new ones.
- At every **joint DSS/Beesolvix technical review meeting**.
- Whenever an implementation decision requires a question to be resolved to proceed.

An unresolved P1 question at the start of Stage 2 is a project blocker and must be escalated immediately.
