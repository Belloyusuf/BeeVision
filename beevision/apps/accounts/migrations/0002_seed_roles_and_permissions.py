"""
Data migration: seed BeeVision roles (Groups) and permissions.

This migration is idempotent — running it multiple times is safe.
It uses get_or_create for every object so it can be re-run after
permission additions without duplicating existing records.

Permissions that have no natural Django model are created under a
sentinel ContentType for the 'accounts' app User model. This is
standard practice for cross-model permissions.
"""

from django.db import migrations


def seed_roles_and_permissions(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")

    # Use the User content type as the sentinel for custom permissions
    User = apps.get_model("accounts", "User")
    ct, _ = ContentType.objects.get_or_create(
        app_label="accounts",
        model="user",
    )

    # Import the role definitions from the roles module.
    # We import here (inside the function) so the migration can still
    # run even if the module is later refactored — the data is
    # captured at migration time.
    from beevision.apps.accounts.roles import PERMISSIONS, ROLES

    # --- Create all permissions ---
    perm_objects: dict[str, object] = {}
    for codename, name in PERMISSIONS.items():
        perm, _ = Permission.objects.get_or_create(
            codename=codename,
            content_type=ct,
            defaults={"name": name},
        )
        perm_objects[codename] = perm

    # --- Create groups (roles) and assign permissions ---
    for role_def in ROLES:
        group, created = Group.objects.get_or_create(name=role_def.name)
        # Build the permission set for this role
        role_perms = [
            perm_objects[code]
            for code in role_def.permissions
            if code in perm_objects
        ]
        group.permissions.set(role_perms)


def remove_roles_and_permissions(apps, schema_editor):
    """Reverse migration: remove all BeeVision-seeded groups and permissions."""
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")

    from beevision.apps.accounts.roles import PERMISSIONS, ROLES

    for role_def in ROLES:
        Group.objects.filter(name=role_def.name).delete()

    Permission.objects.filter(
        codename__in=list(PERMISSIONS.keys()),
        content_type__app_label="accounts",
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        migrations.RunPython(
            seed_roles_and_permissions,
            reverse_code=remove_roles_and_permissions,
        ),
    ]
