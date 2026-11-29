import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("cameras", "0002_add_gateway_fk"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="StreamSession",
            fields=[
                ("id",            models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("profile_token", models.CharField(max_length=50, default="main", verbose_name="stream profile token")),
                ("video_service_session_id", models.CharField(
                    blank=True, db_index=True, max_length=100, verbose_name="video service session ID"
                )),
                ("stream_url",    models.TextField(blank=True, verbose_name="stream URL")),
                ("state", models.CharField(
                    max_length=10, default="starting", db_index=True,
                    choices=[("starting", "Starting"), ("active", "Active"),
                             ("failed", "Failed"), ("ended", "Ended")],
                )),
                ("failure_reason", models.CharField(max_length=300, blank=True)),
                ("started_at",     models.DateTimeField(auto_now_add=True)),
                ("ended_at",       models.DateTimeField(blank=True, null=True)),
                ("camera", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="stream_sessions",
                    to="cameras.camera",
                    verbose_name="camera",
                )),
                ("requested_by", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="stream_sessions",
                    to=settings.AUTH_USER_MODEL,
                    verbose_name="requested by",
                )),
            ],
            options={
                "verbose_name": "stream session",
                "verbose_name_plural": "stream sessions",
                "ordering": ["-started_at"],
            },
        ),
        migrations.AddIndex(model_name="streamsession",
            index=models.Index(fields=["camera", "-started_at"], name="ss_cam_time_idx")),
        migrations.AddIndex(model_name="streamsession",
            index=models.Index(fields=["requested_by", "-started_at"], name="ss_user_time_idx")),
        migrations.AddIndex(model_name="streamsession",
            index=models.Index(fields=["state"], name="ss_state_idx")),
    ]
