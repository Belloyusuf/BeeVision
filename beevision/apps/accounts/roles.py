"""
BeeVision — Role and Permission definitions.

This module is the single source of truth for all roles and permissions.
It is imported by the data migration that seeds the database.

Design rules:
  - Permissions follow the pattern: <action>_<resource>
  - Roles are additive: a user gets everything their role grants.
  - No role automatically grants another role's permissions.
  - Permissions are Django auth.Permission objects tied to a content type.
    For cross-model permissions (e.g. view_stream) we use a proxy model
    or a dedicated Permission created under a sentinel content type.
  - All 8 roles are platform-functional, not tied to DSS rank.
    Any user can be assigned any role regardless of their org position.
"""

from dataclasses import dataclass, field
from typing import FrozenSet

# ---------------------------------------------------------------------------
# Permission codenames (the full list)
# ---------------------------------------------------------------------------
# Format: <action>_<resource>
# Actions: view, add, change, delete, export, assign, resolve, escalate,
#          verify, approve, manage, configure, revoke

PERMISSIONS: dict[str, str] = {
    # --- User management ---
    "view_user":              "Can view user accounts",
    "add_user":               "Can create user accounts",
    "change_user":            "Can edit user accounts",
    "delete_user":            "Can deactivate user accounts",
    "assign_role":            "Can assign roles to users",
    "manage_mfa":             "Can reset MFA for other users",

    # --- Organization ---
    "view_organization":      "Can view organizations",
    "manage_organization":    "Can create and edit organizations",

    # --- Locations ---
    "view_location":          "Can view locations",
    "manage_location":        "Can create and edit locations",

    # --- Camera ---
    "view_camera":            "Can view camera registry entries",
    "add_camera":             "Can register new cameras",
    "change_camera":          "Can edit camera metadata",
    "delete_camera":          "Can disable/deregister cameras",
    "view_camera_credentials":"Can view encrypted camera credentials",
    "change_camera_credentials":"Can update camera credentials",
    "authorize_camera":       "Can approve camera authorization requests",

    # --- Gateway ---
    "view_gateway":           "Can view gateway registry",
    "manage_gateway":         "Can register and configure gateways",

    # --- Video streams ---
    "view_stream":            "Can view live camera streams",
    "export_recording":       "Can export video recordings",
    "manage_stream_profiles": "Can create and edit stream profiles",

    # --- AI analytics ---
    "view_analytics_event":   "Can view AI analytics events",
    "review_analytics_event": "Can confirm or dismiss analytics events",
    "manage_analytics_model": "Can deploy and configure AI models",

    # --- Incidents ---
    "view_incident":          "Can view incidents",
    "add_incident":           "Can create incidents",
    "assign_incident":        "Can assign incidents to officers",
    "resolve_incident":       "Can mark incidents as resolved",
    "escalate_incident":      "Can escalate incidents",

    # --- Investigations ---
    "view_case":              "Can view investigation cases",
    "create_case":            "Can create investigation cases",
    "manage_case":            "Can manage case scope, cameras, time windows",
    "close_case":             "Can close and archive cases",

    # --- Evidence ---
    "view_evidence":          "Can view evidence items",
    "upload_evidence":        "Can upload evidence files",
    "verify_evidence":        "Can verify evidence integrity",
    "export_evidence":        "Can export evidence with chain-of-custody record",
    "delete_evidence":        "Can initiate evidence deletion workflow",
    "approve_evidence_delete":"Can approve evidence deletion requests",

    # --- Maps ---
    "view_map":               "Can view geographic maps",

    # --- Notifications ---
    "manage_notification_rules": "Can create and edit notification rules",

    # --- Audit logs ---
    "view_audit_log":         "Can query and view audit records",
    "export_audit_log":       "Can export audit records",

    # --- System administration ---
    "manage_users":           "Can manage all user accounts",
    "manage_roles":           "Can manage roles and permissions",
    "manage_integrations":    "Can enable and configure external integrations",
    "manage_system_config":   "Can change system-wide configuration",
    "view_system_health":     "Can view infrastructure health dashboards",
}


# ---------------------------------------------------------------------------
# Role definitions
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RoleDefinition:
    name: str
    description: str
    is_privileged: bool          # drives mandatory MFA
    permissions: FrozenSet[str]  # set of permission codenames


ROLES: list[RoleDefinition] = [

    RoleDefinition(
        name="System Administrator",
        description=(
            "Full platform management. Responsible for system configuration, "
            "user management, and infrastructure oversight."
        ),
        is_privileged=True,
        permissions=frozenset(PERMISSIONS.keys()),  # all permissions
    ),

    RoleDefinition(
        name="Security Administrator",
        description=(
            "Manages roles, permissions, and security policy. "
            "Cannot directly access case evidence."
        ),
        is_privileged=True,
        permissions=frozenset({
            "view_user", "add_user", "change_user", "delete_user",
            "assign_role", "manage_mfa",
            "view_organization", "manage_organization",
            "view_location",
            "view_camera", "authorize_camera",
            "view_gateway", "manage_gateway",
            "view_audit_log", "export_audit_log",
            "manage_roles", "manage_integrations", "manage_system_config",
            "view_system_health",
            "manage_notification_rules",
        }),
    ),

    RoleDefinition(
        name="Operations Supervisor",
        description=(
            "Oversees incidents, operator assignments, and escalation management. "
            "Cannot manage users or roles."
        ),
        is_privileged=True,
        permissions=frozenset({
            "view_user",
            "view_organization", "view_location",
            "view_camera", "view_stream",
            "view_gateway",
            "view_analytics_event", "review_analytics_event",
            "view_incident", "add_incident", "assign_incident",
            "resolve_incident", "escalate_incident",
            "view_case", "create_case", "manage_case", "close_case",
            "view_evidence", "verify_evidence",
            "view_map",
            "view_audit_log",
            "view_system_health",
        }),
    ),

    RoleDefinition(
        name="Control Room Operator",
        description=(
            "Live monitoring, incident logging, and camera health. "
            "Scoped to their own organization."
        ),
        is_privileged=False,
        permissions=frozenset({
            "view_location",
            "view_camera", "view_stream",
            "view_gateway",
            "view_analytics_event", "review_analytics_event",
            "view_incident", "add_incident", "escalate_incident",
            "view_map",
        }),
    ),

    RoleDefinition(
        name="Investigator",
        description=(
            "Creates and manages assigned cases. "
            "Camera access scoped to cases. Cannot access evidence outside assigned cases."
        ),
        is_privileged=True,
        permissions=frozenset({
            "view_location",
            "view_camera", "view_stream",
            "view_analytics_event",
            "view_incident",
            "view_case", "create_case", "manage_case",
            "view_evidence", "upload_evidence",
            "view_map",
        }),
    ),

    RoleDefinition(
        name="Evidence Officer",
        description=(
            "Manages evidence upload, custody, and authorized export. "
            "Cannot create or close cases."
        ),
        is_privileged=True,
        permissions=frozenset({
            "view_location",
            "view_camera",
            "view_incident",
            "view_case",
            "view_evidence", "upload_evidence", "verify_evidence",
            "export_evidence", "delete_evidence", "approve_evidence_delete",
            "view_map",
        }),
    ),

    RoleDefinition(
        name="Technical Engineer",
        description=(
            "Registers cameras, configures gateways, manages stream profiles. "
            "Cannot access case or investigation data."
        ),
        is_privileged=False,
        permissions=frozenset({
            "view_location", "manage_location",
            "view_camera", "add_camera", "change_camera",
            "view_camera_credentials", "change_camera_credentials",
            "authorize_camera",
            "view_gateway", "manage_gateway",
            "manage_stream_profiles",
            "manage_analytics_model",
            "view_system_health",
        }),
    ),

    RoleDefinition(
        name="Auditor",
        description=(
            "Read-only access to audit records and compliance reports. "
            "No operational actions."
        ),
        is_privileged=False,
        permissions=frozenset({
            "view_audit_log", "export_audit_log",
            "view_user",
            "view_organization",
            "view_location",
            "view_camera",
            "view_gateway",
            "view_system_health",
        }),
    ),
]

# Fast lookup by name
ROLE_BY_NAME: dict[str, RoleDefinition] = {r.name: r for r in ROLES}

# Privileged role names (for MFA enforcement)
PRIVILEGED_ROLE_NAMES: frozenset[str] = frozenset(
    r.name for r in ROLES if r.is_privileged
)
