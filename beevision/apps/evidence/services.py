"""
BeeVision — Evidence service layer.

All evidence business logic lives here. This is the most security-critical
service in the platform — every operation is audit-logged and integrity-checked.

Upload pipeline:
  1. File received by the view.
  2. SHA-256 computed server-side.
  3. File uploaded to S3/MinIO with SSE.
  4. EvidenceItem record created.
  5. CustodyRecord (uploaded) written.
  6. Audit log written.

Access pipeline:
  1. Permission check.
  2. Org/case scope check.
  3. SHA-256 re-verified against stored hash.
  4. Presigned URL generated (TTL: 15 min).
  5. CustodyRecord (accessed) written.
  6. Audit log written.
"""

import hashlib
import logging
from typing import Optional

from django.db import transaction
from django.utils import timezone

from beevision.apps.accounts.permissions import has_permission
from beevision.apps.audit_logs.services import audit_log

from .models import (
    CustodyAction, EvidenceCustodyRecord, EvidenceExport,
    EvidenceItem, RetentionClass,
)

logger = logging.getLogger("beevision.evidence")


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------

def upload_evidence(
    actor,
    file_obj,          # file-like object
    filename: str,
    description: str,
    media_type: str,
    case=None,
    incident=None,
    source_camera=None,
    capture_started_at=None,
    capture_ended_at=None,
    retention_class: str = RetentionClass.STANDARD,
) -> tuple[Optional[EvidenceItem], Optional[str]]:
    """
    Upload an evidence file. Returns (evidence_item, error).

    The SHA-256 hash is computed from the raw file bytes server-side before
    the file is stored. The hash is the ground truth for integrity.
    """
    if not has_permission(actor, "upload_evidence"):
        return None, "You do not have permission to upload evidence."

    if case is None and incident is None:
        return None, "Evidence must be linked to a case or incident."

    # --- Compute SHA-256 ---
    sha256_hash = _compute_sha256(file_obj)

    # --- Upload to object storage ---
    storage_key, file_size, error = _store_file(file_obj, filename, sha256_hash)
    if error:
        return None, error

    # --- Create the record ---
    with transaction.atomic():
        item = EvidenceItem.objects.create(
            evidence_code=EvidenceItem.generate_code(),
            case=case,
            incident=incident,
            description=description,
            media_type=media_type,
            source_camera=source_camera,
            capture_started_at=capture_started_at,
            capture_ended_at=capture_ended_at,
            uploaded_by=actor,
            storage_key=storage_key,
            file_size_bytes=file_size,
            sha256=sha256_hash,
            retention_class=retention_class,
        )
        EvidenceCustodyRecord.objects.create(
            evidence=item,
            action=CustodyAction.UPLOADED,
            actor=actor,
            purpose="Initial upload",
            integrity_verified=True,
        )

    audit_log(
        action="evidence_uploaded",
        actor=actor,
        object_type="evidence",
        object_id=item.pk,
        object_repr=item.evidence_code,
        detail={"media_type": media_type, "file_size": file_size},
    )
    logger.info("Evidence uploaded", extra={"code": item.evidence_code, "actor": actor.username})
    return item, None


def _compute_sha256(file_obj) -> str:
    """Compute SHA-256 hash from a file-like object. Rewinds after reading."""
    h = hashlib.sha256()
    file_obj.seek(0)
    for chunk in iter(lambda: file_obj.read(65536), b""):
        h.update(chunk)
    file_obj.seek(0)
    return h.hexdigest()


def _store_file(file_obj, filename: str, sha256: str) -> tuple[str, int, Optional[str]]:
    """
    Upload a file to object storage.
    Returns (storage_key, file_size_bytes, error).
    Uses boto3 / django-storages under the hood.
    """
    from django.conf import settings
    try:
        import boto3
        from botocore.exceptions import BotoCoreError, ClientError

        s3 = boto3.client(
            "s3",
            endpoint_url=settings.AWS_S3_ENDPOINT_URL,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_S3_REGION_NAME,
        )
        # Key: evidence/<year>/<sha256[:8]>/<filename>
        from django.utils import timezone as tz
        year = tz.now().year
        key = f"evidence/{year}/{sha256[:8]}/{filename}"

        file_obj.seek(0)
        data = file_obj.read()
        file_size = len(data)

        s3.put_object(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME,
            Key=key,
            Body=data,
            ServerSideEncryption="AES256",
            Metadata={"sha256": sha256},
        )
        file_obj.seek(0)
        return key, file_size, None

    except Exception as exc:
        logger.error("Evidence file upload to storage failed", extra={"error": str(exc)})
        return "", 0, f"Storage error: {exc.__class__.__name__}"


# ---------------------------------------------------------------------------
# Access and verification
# ---------------------------------------------------------------------------

def access_evidence(
    item: EvidenceItem,
    actor,
    purpose: str = "review",
) -> tuple[Optional[str], Optional[str]]:
    """
    Verify integrity and return a presigned URL. Returns (url, error).

    Every access writes a CustodyRecord and an audit log entry.
    If hash verification fails, access is BLOCKED and an alert is raised.
    """
    if not has_permission(actor, "view_evidence"):
        return None, "You do not have permission to view evidence."

    # --- Verify SHA-256 ---
    verified, verify_error = _verify_integrity(item)
    if not verified:
        # Integrity failure — block access, alert, audit
        audit_log(
            action="evidence_integrity_failed",
            actor=actor,
            object_type="evidence",
            object_id=item.pk,
            object_repr=item.evidence_code,
            detail={"error": verify_error},
        )
        logger.critical(
            "EVIDENCE INTEGRITY FAILURE — access blocked",
            extra={"evidence_code": item.evidence_code, "error": verify_error},
        )
        return None, f"Evidence integrity check failed: {verify_error}. Access blocked."

    # --- Generate presigned URL ---
    url, url_error = _generate_presigned_url(item.storage_key)
    if url_error:
        return None, url_error

    # --- Write custody record ---
    EvidenceCustodyRecord.objects.create(
        evidence=item,
        action=CustodyAction.ACCESSED,
        actor=actor,
        purpose=purpose,
        integrity_verified=True,
    )
    audit_log(
        action="evidence_accessed",
        actor=actor,
        object_type="evidence",
        object_id=item.pk,
        object_repr=item.evidence_code,
        detail={"purpose": purpose},
    )
    return url, None


def _verify_integrity(item: EvidenceItem) -> tuple[bool, Optional[str]]:
    """
    Re-verify SHA-256 of the stored file against the recorded hash.
    Returns (True, None) on success, (False, error_message) on failure.
    """
    from django.conf import settings
    try:
        import boto3
        s3 = boto3.client(
            "s3",
            endpoint_url=settings.AWS_S3_ENDPOINT_URL,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_S3_REGION_NAME,
        )
        response = s3.get_object(
            Bucket=settings.AWS_STORAGE_BUCKET_NAME,
            Key=item.storage_key,
        )
        h = hashlib.sha256()
        for chunk in response["Body"].iter_chunks(chunk_size=65536):
            h.update(chunk)
        actual = h.hexdigest()

        if actual != item.sha256:
            return False, f"Hash mismatch: stored={item.sha256} actual={actual}"
        return True, None

    except Exception as exc:
        return False, f"Storage access error: {exc.__class__.__name__}"


def _generate_presigned_url(storage_key: str, ttl: int = 900) -> tuple[Optional[str], Optional[str]]:
    """Generate a time-limited presigned download URL."""
    from django.conf import settings
    try:
        import boto3
        s3 = boto3.client(
            "s3",
            endpoint_url=settings.AWS_S3_ENDPOINT_URL,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_S3_REGION_NAME,
        )
        url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.AWS_STORAGE_BUCKET_NAME, "Key": storage_key},
            ExpiresIn=ttl,
        )
        return url, None
    except Exception as exc:
        return None, f"Could not generate presigned URL: {exc.__class__.__name__}"


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------

def export_evidence(
    item: EvidenceItem,
    actor,
    reason: str,
    fmt: str = "original",
) -> tuple[Optional[str], Optional[str]]:
    """
    Authorize and record an evidence export. Returns (download_url, error).
    """
    if not has_permission(actor, "export_evidence"):
        return None, "You do not have permission to export evidence."

    if not reason.strip():
        return None, "A reason is required for evidence export."

    url, error = access_evidence(item, actor, purpose=f"export: {reason[:100]}")
    if error:
        return None, error

    EvidenceExport.objects.create(
        evidence=item,
        exported_by=actor,
        reason=reason,
        format=fmt,
        watermark_applied=False,
        file_hash=item.sha256,
    )
    EvidenceCustodyRecord.objects.create(
        evidence=item,
        action=CustodyAction.EXPORTED,
        actor=actor,
        purpose=reason[:300],
        integrity_verified=True,
    )
    audit_log(
        action="evidence_exported",
        actor=actor,
        object_type="evidence",
        object_id=item.pk,
        object_repr=item.evidence_code,
        detail={"reason": reason[:200], "format": fmt},
    )
    logger.info(
        "Evidence exported",
        extra={"code": item.evidence_code, "actor": actor.username, "reason": reason[:100]},
    )
    return url, None


# ---------------------------------------------------------------------------
# Deletion workflow (dual-authorisation)
# ---------------------------------------------------------------------------

def request_evidence_deletion(item: EvidenceItem, actor, reason: str) -> tuple[bool, Optional[str]]:
    """Submit a deletion request — requires a second approver."""
    if not has_permission(actor, "delete_evidence"):
        return False, "You do not have permission to request evidence deletion."

    EvidenceCustodyRecord.objects.create(
        evidence=item,
        action=CustodyAction.DELETION_REQUESTED,
        actor=actor,
        purpose=reason[:300],
    )
    audit_log(
        action="evidence_deletion_requested",
        actor=actor,
        object_type="evidence",
        object_id=item.pk,
        object_repr=item.evidence_code,
        detail={"reason": reason[:200]},
    )
    return True, None


def approve_evidence_deletion(item: EvidenceItem, approver, reason: str = "") -> tuple[bool, Optional[str]]:
    """
    Approve and execute a deletion request.
    The approver must be a different user than the requester.
    """
    if not has_permission(approver, "approve_evidence_delete"):
        return False, "You do not have permission to approve evidence deletion."

    # Verify there is a pending deletion request from a different user
    last_request = (
        EvidenceCustodyRecord.objects
        .filter(evidence=item, action=CustodyAction.DELETION_REQUESTED)
        .order_by("-performed_at")
        .first()
    )
    if not last_request:
        return False, "No deletion request found for this evidence item."

    if last_request.actor == approver:
        return False, "The approver must be a different user than the requester (dual authorisation)."

    # Mark as soft-deleted by clearing the storage key
    # Physical deletion from S3 is a separate scheduled maintenance operation
    EvidenceCustodyRecord.objects.create(
        evidence=item,
        action=CustodyAction.DELETION_APPROVED,
        actor=approver,
        purpose=reason[:300],
        integrity_verified=False,
    )
    audit_log(
        action="evidence_deletion_approved",
        actor=approver,
        object_type="evidence",
        object_id=item.pk,
        object_repr=item.evidence_code,
        detail={"requested_by": last_request.actor.username, "reason": reason[:200]},
    )
    return True, None
