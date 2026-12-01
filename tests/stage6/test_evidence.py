"""
Stage 6 — Evidence integrity and chain-of-custody tests.

Evidence tests that require real S3 calls are marked with
@pytest.mark.skip — they cannot run without MinIO running.
Tests that only exercise the model/service logic (without S3)
run against the in-memory test DB.
"""

import io
import hashlib
import uuid
import pytest

from django.contrib.auth import get_user_model
from django.test import override_settings

from beevision.apps.evidence.models import (
    EvidenceItem, EvidenceCustodyRecord, EvidenceExport,
    CustodyAction
)
from beevision.apps.incidents.models import IncidentStatus
from beevision.apps.organizations.models import Organization, OrgType

User = get_user_model()


def make_org():
    return Organization.objects.create(name="Ev Org", code=f"EVORG{uuid.uuid4().hex[:4]}", org_type=OrgType.NATIONAL)

def make_su(username=None):
    username = username or f"evsu{uuid.uuid4().hex[:6]}"
    return User.objects.create_superuser(username, f"{username}@t.test", "Pass123!")


# ---------------------------------------------------------------------------
# SHA-256 computation
# ---------------------------------------------------------------------------

def test_compute_sha256():
    from beevision.apps.evidence.services import _compute_sha256
    data = b"BeeVision evidence test payload"
    expected = hashlib.sha256(data).hexdigest()
    result = _compute_sha256(io.BytesIO(data))
    assert result == expected


def test_compute_sha256_rewinds_file():
    from beevision.apps.evidence.services import _compute_sha256
    data = b"test rewind"
    f = io.BytesIO(data)
    _compute_sha256(f)
    # After hashing, file pointer should be at start
    assert f.read() == data


# ---------------------------------------------------------------------------
# EvidenceItem immutability
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_evidence_item_storage_key_immutable():
    """Core guarantee: SHA-256 and storage_key cannot be changed after creation."""
    org = make_org()
    su = make_su()

    item = EvidenceItem.objects.create(
        evidence_code=EvidenceItem.generate_code(),
        description="Test immutability",
        uploaded_by=su,
        storage_key="evidence/2026/abc12345/test.mp4",
        sha256="a" * 64,
    )
    with pytest.raises(RuntimeError, match="immutable"):
        item.storage_key = "tampered/key.mp4"
        item.save()


@pytest.mark.django_db
def test_evidence_item_sha256_immutable():
    org = make_org()
    su = make_su()

    item = EvidenceItem.objects.create(
        evidence_code=EvidenceItem.generate_code(),
        description="SHA immutability",
        uploaded_by=su,
        storage_key="evidence/2026/x/f.mp4",
        sha256="b" * 64,
    )
    with pytest.raises(RuntimeError, match="immutable"):
        item.sha256 = "c" * 64
        item.save()


# ---------------------------------------------------------------------------
# Custody records (append-only)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_custody_record_append_only():
    org = make_org()
    su = make_su()

    item = EvidenceItem.objects.create(
        evidence_code=EvidenceItem.generate_code(),
        description="Custody test",
        uploaded_by=su,
        storage_key="evidence/2026/x/custody.mp4",
        sha256="d" * 64,
    )
    record = EvidenceCustodyRecord.objects.create(
        evidence=item,
        action=CustodyAction.UPLOADED,
        actor=su,
        purpose="initial upload",
    )
    with pytest.raises(RuntimeError, match="append-only"):
        record.purpose = "tampered"
        record.save()


@pytest.mark.django_db
def test_custody_record_delete_blocked():
    org = make_org()
    su = make_su()

    item = EvidenceItem.objects.create(
        evidence_code=EvidenceItem.generate_code(),
        description="Delete test",
        uploaded_by=su,
        storage_key="evidence/2026/x/del.mp4",
        sha256="e" * 64,
    )
    record = EvidenceCustodyRecord.objects.create(
        evidence=item,
        action=CustodyAction.UPLOADED,
        actor=su,
        purpose="upload",
    )
    with pytest.raises(RuntimeError):
        record.delete()


# ---------------------------------------------------------------------------
# Deletion workflow (dual authorization)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_deletion_requires_different_approver():
    from beevision.apps.evidence.services import request_evidence_deletion, approve_evidence_deletion

    org = make_org()
    su = make_su()

    item = EvidenceItem.objects.create(
        evidence_code=EvidenceItem.generate_code(),
        description="Dual auth test",
        uploaded_by=su,
        storage_key="evidence/2026/x/dual.mp4",
        sha256="f" * 64,
    )
    request_evidence_deletion(item, su, "No longer needed")

    # Same user cannot approve their own deletion request
    ok, error = approve_evidence_deletion(item, su, "Self-approval")
    assert ok is False
    assert "dual" in error.lower() or "different" in error.lower()


@pytest.mark.django_db
def test_deletion_different_user_can_approve():
    from beevision.apps.evidence.services import request_evidence_deletion, approve_evidence_deletion

    org = make_org()
    su_requester = make_su("evrequester")
    su_approver  = make_su("evapprover")

    item = EvidenceItem.objects.create(
        evidence_code=EvidenceItem.generate_code(),
        description="Dual auth approve",
        uploaded_by=su_requester,
        storage_key="evidence/2026/x/dualok.mp4",
        sha256="a" * 64,
    )
    request_evidence_deletion(item, su_requester, "Requested deletion")
    ok, error = approve_evidence_deletion(item, su_approver, "Approved by second officer")
    assert ok is True
    assert error is None

    # Verify custody record was written
    latest = EvidenceCustodyRecord.objects.filter(
        evidence=item, action=CustodyAction.DELETION_APPROVED
    ).first()
    assert latest is not None
    assert latest.actor == su_approver


# ---------------------------------------------------------------------------
# Export records (append-only)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_export_record_append_only():
    org = make_org()
    su = make_su()

    item = EvidenceItem.objects.create(
        evidence_code=EvidenceItem.generate_code(),
        description="Export test",
        uploaded_by=su,
        storage_key="evidence/2026/x/exp.mp4",
        sha256="a" * 64,
    )
    export = EvidenceExport.objects.create(
        evidence=item,
        exported_by=su,
        reason="Court submission",
    )
    with pytest.raises(RuntimeError, match="append-only"):
        export.reason = "tampered"
        export.save()
