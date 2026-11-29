"""
Add a proper FK from User.organization to organizations.Organization.

The original migration stored organization_id as a bare UUIDField
to avoid a circular import at that stage. Now that the organizations
app exists, we replace it with a real FK.

Data is preserved: existing UUID values match organization PKs.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_seed_roles_and_permissions"),
        ("organizations", "0001_initial"),
    ]

    operations = [
        # Remove the bare UUID field
        migrations.RemoveField(
            model_name="user",
            name="organization_id",
        ),
        # Add the proper FK
        migrations.AddField(
            model_name="user",
            name="organization",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="users",
                to="organizations.organization",
                verbose_name="organization",
                help_text="The organization this user belongs to.",
            ),
        ),
    ]
