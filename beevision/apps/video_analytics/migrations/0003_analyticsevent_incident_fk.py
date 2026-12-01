"""
Add the deferred FK from AnalyticsEvent to Incident.
Deferred from 0001 to avoid a circular dependency with the incidents app.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("video_analytics", "0002_seed_model_registry"),
        ("incidents",        "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="analyticsevent",
            name="incident",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="analytics_events",
                to="incidents.incident",
                verbose_name="linked incident",
            ),
        ),
    ]
