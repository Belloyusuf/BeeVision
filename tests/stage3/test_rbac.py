"""
Stage 3 — RBAC tests.

Verifies the seeded roles have the correct permissions and that
access boundaries hold — especially the critical 'cannot' constraints.
"""

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission

User = get_user_model()


def get_or_create_role_group(role_name: str) -> Group:
    """Get a seeded role group, creating it if the seed migration hasn't run."""
    group, _ = Group.objects.get_or_create(name=role_name)
    return group


def user_with_role(role_name: str) -> User:
    username = role_name.lower().replace(" ", "_")[:30]
    user = User.objects.create_user(
        username=f"test_{username}",
        email=f"{username}@beevision.test",
        password="TestPass123!",
    )
    group = get_or_create_role_group(role_name)
    user.groups.add(group)
    return user


# ---------------------------------------------------------------------------
# Role definition integrity
# ---------------------------------------------------------------------------

def test_all_8_roles_defined():
    from beevision.apps.accounts.roles import ROLES
    role_names = {r.name for r in ROLES}
    expected = {
        "System Administrator", "Security Administrator",
        "Operations Supervisor", "Control Room Operator",
        "Investigator", "Evidence Officer",
        "Technical Engineer", "Auditor",
    }
    assert role_names == expected


def test_privileged_roles_correct():
    from beevision.apps.accounts.roles import ROLES
    privileged = {r.name for r in ROLES if r.is_privileged}
    expected_privileged = {
        "System Administrator", "Security Administrator",
        "Operations Supervisor", "Investigator", "Evidence Officer",
    }
    assert privileged == expected_privileged


def test_all_permission_codenames_in_every_role_are_valid():
    from beevision.apps.accounts.roles import ROLES, PERMISSIONS
    valid = set(PERMISSIONS.keys())
    for role in ROLES:
        invalid = role.permissions - valid
        assert invalid == frozenset(), (
            f"Role '{role.name}' references unknown permissions: {invalid}"
        )


def test_system_administrator_has_all_permissions():
    from beevision.apps.accounts.roles import ROLES, PERMISSIONS
    sys_admin = next(r for r in ROLES if r.name == "System Administrator")
    assert sys_admin.permissions == frozenset(PERMISSIONS.keys())


# ---------------------------------------------------------------------------
# Critical 'cannot' boundaries
# ---------------------------------------------------------------------------

def test_control_room_operator_cannot_export_recording():
    from beevision.apps.accounts.roles import ROLE_BY_NAME
    role = ROLE_BY_NAME["Control Room Operator"]
    assert "export_recording" not in role.permissions


def test_control_room_operator_cannot_manage_users():
    from beevision.apps.accounts.roles import ROLE_BY_NAME
    role = ROLE_BY_NAME["Control Room Operator"]
    assert "manage_users" not in role.permissions
    assert "add_user" not in role.permissions


def test_investigator_cannot_manage_users():
    from beevision.apps.accounts.roles import ROLE_BY_NAME
    role = ROLE_BY_NAME["Investigator"]
    assert "manage_users" not in role.permissions
    assert "add_user" not in role.permissions


def test_evidence_officer_cannot_create_cases():
    from beevision.apps.accounts.roles import ROLE_BY_NAME
    role = ROLE_BY_NAME["Evidence Officer"]
    assert "create_case" not in role.permissions
    assert "close_case" not in role.permissions


def test_technical_engineer_cannot_access_case_data():
    from beevision.apps.accounts.roles import ROLE_BY_NAME
    role = ROLE_BY_NAME["Technical Engineer"]
    assert "view_case" not in role.permissions
    assert "view_incident" not in role.permissions
    assert "view_evidence" not in role.permissions


def test_auditor_is_read_only():
    from beevision.apps.accounts.roles import ROLE_BY_NAME
    role = ROLE_BY_NAME["Auditor"]
    write_actions = {p for p in role.permissions if p.startswith(
        ("add_", "change_", "delete_", "manage_", "assign_", "resolve_",
         "escalate_", "approve_", "export_", "upload_", "create_", "close_")
    )}
    # Auditor may export audit logs — that's explicitly intended
    allowed_writes = {"export_audit_log"}
    unexpected_writes = write_actions - allowed_writes
    assert unexpected_writes == frozenset(), (
        f"Auditor has unexpected write permissions: {unexpected_writes}"
    )


def test_view_camera_credentials_separate_from_view_camera():
    from beevision.apps.accounts.roles import ROLE_BY_NAME
    # Operations Supervisor can view cameras but NOT their credentials
    ops_sup = ROLE_BY_NAME["Operations Supervisor"]
    assert "view_camera" in ops_sup.permissions
    assert "view_camera_credentials" not in ops_sup.permissions


# ---------------------------------------------------------------------------
# Permission mixin — view-layer enforcement
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_permission_required_mixin_denies_without_permission(rf):
    from django.core.exceptions import PermissionDenied
    from beevision.apps.accounts.permissions import PermissionRequiredMixin
    from django.views import View

    class ProtectedView(PermissionRequiredMixin, View):
        required_permission = "export_recording"
        def get(self, request): return "ok"

    user = User.objects.create_user("noperm", "np@t.test", "Pass123!")
    request = rf.get("/protected/")
    request.user = user

    view = ProtectedView.as_view()
    with pytest.raises(PermissionDenied):
        view(request)


@pytest.mark.django_db
def test_role_required_mixin_denies_wrong_role(rf):
    from django.core.exceptions import PermissionDenied
    from beevision.apps.accounts.permissions import RoleRequiredMixin
    from django.views import View

    class AdminOnlyView(RoleRequiredMixin, View):
        required_roles = ["System Administrator"]
        def get(self, request): return "ok"

    group, _ = Group.objects.get_or_create(name="Auditor")
    user = User.objects.create_user("wrongrole", "wr@t.test", "Pass123!")
    user.groups.add(group)
    request = rf.get("/admin-only/")
    request.user = user

    view = AdminOnlyView.as_view()
    with pytest.raises(PermissionDenied):
        view(request)
