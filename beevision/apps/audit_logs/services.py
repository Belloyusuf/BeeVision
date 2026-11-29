"""
BeeVision — Audit log service.

The single write path for all audit records. Every sensitive operation
in the platform must call audit_log() or one of the action-specific
helpers below.

Key design rule: the detail dict is sanitized — sensitive field names
are stripped before storage. Sensitive values are NEVER logged.
"""

import logging
import re
from typing import Any, Optional

from django.contrib.auth import get_user_model

from .models import AuditRecord

logger = logging.getLogger("beevision.audit")

User = get_user_model()

# Field names stripped from detail payloads before storage
_SENSITIVE_FIELD_PATTERN = re.compile(
    r"(password|passwd|secret|token|credential|api_key|private_key|mfa)",
    re.IGNORECASE,
)


def _sanitize_detail(detail: Optional[dict]) -> dict:
    """Remove any sensitive keys and their values from the detail dict."""
    if not detail:
        return {}
    cleaned = {}
    for key, value in detail.items():
        if _SENSITIVE_FIELD_PATTERN.search(str(key)):
            cleaned[key] = "***REDACTED***"
        else:
            cleaned[key] = value
    return cleaned


def audit_log(
    *,
    action: str,
    actor=None,
    actor_ip: Optional[str] = None,
    object_type: str = "",
    object_id: Optional[Any] = None,
    object_repr: str = "",
    detail: Optional[dict] = None,
    request_id: str = "",
    skip_db: bool = False,
) -> Optional[AuditRecord]:
    """
    Write an audit record. This is the ONLY sanctioned write path.

    Keyword-only arguments to prevent positional mix-ups.

    Returns the created AuditRecord, or None if the write failed
    (audit write failures are logged CRITICAL and alerted, never silent).

    skip_db=True is used in test fixtures only.
    """
    try:
        record = AuditRecord.objects.create(
            actor=actor if (actor and getattr(actor, "is_authenticated", False)) else None,
            actor_username=getattr(actor, "username", "") if actor else "",
            actor_ip=actor_ip,
            action=action,
            object_type=object_type,
            object_id=object_id,
            object_repr=object_repr[:200] if object_repr else "",
            detail=_sanitize_detail(detail),
            request_id=request_id,
        )
        return record
    except Exception as exc:
        # An audit write failure is a zero-tolerance alert condition
        logger.critical(
            "AUDIT WRITE FAILED — action=%s actor=%s error=%s",
            action,
            getattr(actor, "username", "system"),
            str(exc),
        )
        return None


# ---------------------------------------------------------------------------
# Common action-specific helpers
# ---------------------------------------------------------------------------

def audit_login_success(request, user) -> None:
    audit_log(
        action="login_success",
        actor=user,
        actor_ip=_client_ip(request),
        object_type="user",
        object_id=user.pk,
        object_repr=user.username,
        request_id=getattr(request, "request_id", ""),
    )


def audit_login_failure(request, username: str) -> None:
    audit_log(
        action="login_failure",
        actor_ip=_client_ip(request),
        object_type="user",
        object_repr=username[:150],
        detail={"username": username[:150]},
        request_id=getattr(request, "request_id", ""),
    )


def audit_logout(request) -> None:
    user = getattr(request, "user", None)
    audit_log(
        action="logout",
        actor=user if user and user.is_authenticated else None,
        actor_ip=_client_ip(request),
        object_type="user",
        object_id=user.pk if user and user.is_authenticated else None,
        object_repr=user.username if user and user.is_authenticated else "",
        request_id=getattr(request, "request_id", ""),
    )


def audit_camera_access(request, camera, action: str = "camera_accessed") -> None:
    audit_log(
        action=action,
        actor=request.user if request.user.is_authenticated else None,
        actor_ip=_client_ip(request),
        object_type="camera",
        object_id=camera.pk,
        object_repr=camera.code,
        request_id=getattr(request, "request_id", ""),
    )


def audit_stream_access(request, camera, session_id) -> None:
    audit_log(
        action="stream_access",
        actor=request.user if request.user.is_authenticated else None,
        actor_ip=_client_ip(request),
        object_type="camera",
        object_id=camera.pk,
        object_repr=camera.code,
        detail={"stream_session_id": str(session_id)},
        request_id=getattr(request, "request_id", ""),
    )


def audit_evidence_access(request, evidence, action: str = "evidence_accessed") -> None:
    audit_log(
        action=action,
        actor=request.user if request.user.is_authenticated else None,
        actor_ip=_client_ip(request),
        object_type="evidence",
        object_id=evidence.pk,
        object_repr=getattr(evidence, "evidence_code", ""),
        request_id=getattr(request, "request_id", ""),
    )


def audit_role_change(request, target_user, role_name: str, granted: bool) -> None:
    audit_log(
        action="role_granted" if granted else "role_revoked",
        actor=request.user if request.user.is_authenticated else None,
        actor_ip=_client_ip(request),
        object_type="user",
        object_id=target_user.pk,
        object_repr=target_user.username,
        detail={"role": role_name},
        request_id=getattr(request, "request_id", ""),
    )


def audit_admin_action(
    request, action: str, object_type: str, object_id=None, detail=None
) -> None:
    audit_log(
        action=action,
        actor=request.user if request.user.is_authenticated else None,
        actor_ip=_client_ip(request),
        object_type=object_type,
        object_id=object_id,
        detail=detail,
        request_id=getattr(request, "request_id", ""),
    )


def _client_ip(request) -> Optional[str]:
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")
