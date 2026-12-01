# BeeVision — Testing Strategy

**Version:** 1.0.0
**Status:** Stage 7
**Last Updated:** 2026-11-28

---

## 1. Testing Philosophy

BeeVision is a government security platform. Testing is not optional and not aspirational — it is a gate that determines whether code can be deployed. The key principles:

1. **Test behaviour, not implementation.** Tests assert that the system does what it is supposed to do, not how it does it internally.
2. **Security and governance rules are tested explicitly.** The append-only audit log, evidence immutability, state machine transitions, and permission boundaries all have specific tests.
3. **Mock infrastructure at the boundaries.** Database and cache are real (PostGIS). External services (Video Service, AI Service, MinIO, cameras) are mocked unless explicitly testing integration.
4. **No test data involving real people.** All fixtures use synthetic data.

---

## 2. Test Categories

| Category | Marker | Runs DB? | Speed | Description |
|---|---|---|---|---|
| Smoke | `@pytest.mark.smoke` | Yes | Fast | Minimal sanity checks — settings load, DB connects, health endpoint |
| Unit | `@pytest.mark.unit` | No | Very fast | Pure logic with no I/O |
| Integration | `@pytest.mark.integration` | Yes | Medium | Model + service + DB interactions |
| Slow | `@pytest.mark.slow` | Yes | Slow | Tasks that take >1s (Celery eager, complex queries) |

---

## 3. Test Structure

```
tests/
├── conftest.py           # Shared fixtures: user_factory, api_client, etc.
├── test_smoke.py         # Stage 2 acceptance criteria
├── stage3/
│   ├── test_accounts.py  # Auth, lockout, MFA, permissions
│   ├── test_rbac.py      # Role boundaries and 'cannot' constraints
│   ├── test_cameras.py   # State machine, credentials, health checks
│   ├── test_organizations.py
│   ├── test_gateways.py  # Token auth, heartbeat, sync
│   └── test_audit_logs.py # Immutability, sanitization
├── stage4/
│   ├── test_connectors.py # Factory, mock/RTSP/ONVIF, URL construction
│   └── test_stream_sessions.py # Authorization layers, layout, health task
├── stage5/
│   └── test_analytics.py  # Registry, pipeline, review, governance rule
└── stage6/
    ├── test_incidents.py   # State machine, notes, activity log
    ├── test_investigations.py # Camera scope, time window, closure
    ├── test_evidence.py    # SHA-256, immutability, dual-auth deletion
    └── test_notifications.py # Rule matching, dispatch, read/unread
```

---

## 4. Running Tests

```bash
# Full suite with coverage
make test

# Smoke tests only (< 30 seconds — run after every deployment)
make test-smoke

# Unit tests only (no DB)
make test-unit

# Exclude slow tests (for rapid local feedback)
make test-fast

# A specific module
pytest tests/stage6/test_evidence.py -v

# A specific test
pytest tests/stage6/test_evidence.py::test_evidence_item_sha256_immutable -v

# With coverage report
pytest --cov=beevision --cov-report=html
# Open htmlcov/index.html in browser
```

---

## 5. Coverage Requirements

| Stage | Target | Current (approximate) |
|---|---|---|
| Core business logic (services, models) | ≥ 80% | Requires real run to measure |
| Security-critical paths | 100% | Enforced by specific test cases |
| Views | ≥ 60% | Lower because views are thin |
| Migrations | Excluded | Auto-generated |
| Settings | Excluded | Environment-specific |

The `fail_under` in `pyproject.toml` starts at 0 and will be raised incrementally as the test suite matures. It must reach 80% before pilot go-live.

---

## 6. Security-Critical Tests (Must Never Be Removed)

These tests exist to enforce governance rules. Any change that causes them to fail is a governance regression, not a test regression:

| Test | File | Governance rule enforced |
|---|---|---|
| `test_registered_directly_to_connected_is_invalid` | stage3/test_cameras.py | Reachability ≠ authorization |
| `test_audit_record_save_raises_on_update` | stage3/test_audit_logs.py | Audit records immutable |
| `test_audit_record_delete_raises` | stage3/test_audit_logs.py | Audit records immutable |
| `test_evidence_item_sha256_immutable` | stage6/test_evidence.py | Evidence integrity |
| `test_evidence_item_storage_key_immutable` | stage6/test_evidence.py | Evidence integrity |
| `test_deletion_requires_different_approver` | stage6/test_evidence.py | Dual-authorisation |
| `test_all_new_events_start_as_pending` | stage5/test_analytics.py | No automated AI verdicts |
| `test_assert_investigator_camera_access_outside_window` | stage6/test_investigations.py | Time-window scope enforcement |
| `test_note_delete_blocked` | stage6/test_incidents.py | Append-only notes |

---

## 7. Test Data Policy

- **No real names, addresses, ID numbers, or biometric data** in any test fixture.
- Synthetic data only: `factory_boy` + `Faker` with `locale='en_GB'` or plain dummy values.
- Camera codes follow the pattern `TEST-NNN` to distinguish from real deployments.
- If a test references a real-sounding organization name, it must be clearly fictional.

---

## 8. CI Integration

The GitHub Actions pipeline (`.github/workflows/ci.yml`) runs:

1. **On every push** to `main`: full pipeline (lint → security → test → Docker build)
2. **On pull requests**: same pipeline — PRs cannot merge unless all checks pass
3. **Security gate**: Bandit HIGH findings and pip-audit vulnerabilities block the pipeline

The test job spins up real PostgreSQL+PostGIS and Redis services in GitHub Actions, so the full DB-backed test suite runs in CI without mocking.

---

## 9. Pre-Deployment Test Gate

Before every production deployment, `deploy.sh` requires:

1. `scripts/smoke_test.sh` passes against the deployed environment.
2. If smoke tests fail, the script rolls back automatically and exits non-zero.
3. The deployer is responsible for running `make security-check` before deploying any code that touches security-sensitive paths.

---

## 10. Planned Test Additions (Post-Pilot)

| Area | Tests to add |
|---|---|
| Load / performance | Locust scripts for concurrent camera streams and API requests |
| Gateway reconnection | Integration test for buffered event replay after simulated outage |
| Evidence integrity under corruption | Tamper a file in MinIO, verify access is blocked |
| Penetration test findings | Each finding from the authorized pentest generates a regression test |
| Analytics model accuracy | Precision/recall tests against a labeled synthetic dataset |
