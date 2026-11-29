"""
Add the deferred Gateway FK to Camera.

The FK was deferred in 0001 to avoid a circular dependency between
the cameras and gateways apps. Now that gateways/0001_initial exists
this migration adds it safely.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("cameras",  "0001_initial"),
        ("gateways", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="camera",
            name="gateway",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="cameras",
                to="gateways.gateway",
                verbose_name="gateway",
            ),
        ),
        migrations.AddIndex(
            model_name="camera",
            index=models.Index(fields=["gateway"], name="cam_gw_idx"),
        ),
    ]
