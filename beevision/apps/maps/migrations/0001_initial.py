import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("cameras",        "0002_add_gateway_fk"),
        ("investigations", "0001_initial"),
        ("video_analytics","0003_analyticsevent_incident_fk"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="CameraSighting",
            fields=[
                ("id",          models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("observed_at", models.DateTimeField(db_index=True)),
                ("description", models.TextField(blank=True)),
                ("detail",      models.JSONField(blank=True, default=dict)),
                ("created_at",  models.DateTimeField(auto_now_add=True)),
                ("camera",       models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                    related_name="sightings", to="cameras.camera")),
                ("case",         models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="sightings", to="investigations.investigationcase")),
                ("source_event", models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="sightings", to="video_analytics.analyticsevent")),
                ("recorded_by",  models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL,
                    to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "camera sighting", "ordering": ["-observed_at"]},
        ),
        migrations.AddIndex(model_name="camerasighting",
            index=models.Index(fields=["camera", "-observed_at"], name="sight_cam_time_idx")),
        migrations.AddIndex(model_name="camerasighting",
            index=models.Index(fields=["case"], name="sight_case_idx")),
    ]
