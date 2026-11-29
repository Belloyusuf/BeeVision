"""
Revoke UPDATE and DELETE on the audit_logs_auditrecord table from the
application database user (DB_USER env var).

This enforces append-only at the database level, independent of
application-layer controls. Even if application code is compromised,
audit records cannot be modified or deleted through the app DB connection.

NOTE: This migration uses RunSQL with raw PostgreSQL. It is intentionally
not reversible — removing this protection would be a security regression.
The reverse operation is a no-op with a warning comment.
"""

from django.conf import settings
from django.db import migrations


def revoke_audit_permissions(apps, schema_editor):
    db_user = getattr(settings, "DATABASES", {}).get("default", {}).get("USER", "")
    if not db_user:
        # In test environments (SQLite or missing config), skip silently
        return

    # Only execute on PostgreSQL
    vendor = schema_editor.connection.vendor
    if vendor != "postgresql":
        return

    schema_editor.execute(
        f'REVOKE UPDATE, DELETE ON "audit_logs_auditrecord" FROM "{db_user}";'
    )


def noop_reverse(apps, schema_editor):
    """
    Intentionally not reversed — restoring UPDATE/DELETE would be a
    deliberate security downgrade requiring a manual DBA action.
    """
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("audit_logs", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            revoke_audit_permissions,
            reverse_code=noop_reverse,
        ),
    ]
