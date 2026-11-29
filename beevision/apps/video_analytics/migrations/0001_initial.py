import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("cameras", "0002_add_gateway_fk"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        # incidents FK — declared nullable; incidents app added in Stage 6
    ]

    operations = [
        # --- AnalyticsModel ---
        migrations.CreateModel(
            name="AnalyticsModel",
            fields=[
                ("id",                  models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("identifier",          models.CharField(max_length=100)),
                ("version",             models.CharField(max_length=20)),
                ("task_type",           models.CharField(max_length=15, choices=[
                    ("motion","Motion Detection"), ("person","Person Detection"),
                    ("vehicle","Vehicle Detection"), ("vehicle_class","Vehicle Classification"),
                    ("intrusion","Restricted Area Intrusion"), ("line_crossing","Line Crossing"),
                    ("crowd_density","Crowd Density Estimation"), ("tampering","Camera Tampering Detection"),
                    ("scene_change","Scene Change Detection"), ("object","Object Detection (General)"),
                ])),
                ("description",         models.TextField(blank=True)),
                ("config_schema",       models.JSONField(blank=True, default=dict)),
                ("evaluation_metrics",  models.JSONField(blank=True, default=dict)),
                ("artifact_uri",        models.TextField(blank=True)),
                ("deployment_status",   models.CharField(max_length=15, default="registered", db_index=True,
                                         choices=[("registered","Registered"),("staging","Staging"),
                                                  ("production","Production"),("retired","Retired")])),
                ("requires_gpu",        models.BooleanField(default=False)),
                ("reference_fps",       models.FloatField(blank=True, null=True)),
                ("created_at",          models.DateTimeField(auto_now_add=True)),
                ("updated_at",          models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "analytics model", "ordering": ["identifier", "version"]},
        ),
        migrations.AlterUniqueTogether(name="analyticsmodel", unique_together={("identifier", "version")}),

        # --- AnalyticsConfiguration ---
        migrations.CreateModel(
            name="AnalyticsConfiguration",
            fields=[
                ("id",                    models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("params",               models.JSONField(blank=True, default=dict)),
                ("confidence_threshold", models.DecimalField(max_digits=4, decimal_places=3, default="0.600")),
                ("is_active",            models.BooleanField(default=True, db_index=True)),
                ("created_at",           models.DateTimeField(auto_now_add=True)),
                ("updated_at",           models.DateTimeField(auto_now=True)),
                ("camera", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="analytics_configurations",
                    to="cameras.camera",
                )),
                ("model", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="configurations",
                    to="video_analytics.analyticsmodel",
                )),
                ("created_by", models.ForeignKey(
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="created_analytics_configs",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={"verbose_name": "analytics configuration", "ordering": ["camera", "model"]},
        ),
        migrations.AddIndex(model_name="analyticsconfiguration",
            index=models.Index(fields=["camera", "is_active"], name="ac_cam_active_idx")),

        # --- AnalyticsEvent ---
        migrations.CreateModel(
            name="AnalyticsEvent",
            fields=[
                ("id",                models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("model_identifier",  models.CharField(max_length=100)),
                ("model_version",     models.CharField(max_length=20)),
                ("task_type",         models.CharField(max_length=15, db_index=True, choices=[
                    ("motion","Motion Detection"), ("person","Person Detection"),
                    ("vehicle","Vehicle Detection"), ("vehicle_class","Vehicle Classification"),
                    ("intrusion","Restricted Area Intrusion"), ("line_crossing","Line Crossing"),
                    ("crowd_density","Crowd Density Estimation"), ("tampering","Camera Tampering Detection"),
                    ("scene_change","Scene Change Detection"), ("object","Object Detection (General)"),
                ])),
                ("confidence",        models.DecimalField(max_digits=5, decimal_places=4)),
                ("occurred_at",       models.DateTimeField(db_index=True)),
                ("payload",           models.JSONField(blank=True, default=dict)),
                ("frame_ref",         models.CharField(blank=True, max_length=500)),
                ("review_status",     models.CharField(max_length=10, default="pending", db_index=True,
                                       choices=[("pending","Pending Review"),("confirmed","Confirmed"),
                                                ("dismissed","Dismissed"),("escalated","Escalated to Incident")])),
                ("review_note",       models.TextField(blank=True)),
                ("reviewed_at",       models.DateTimeField(blank=True, null=True)),
                ("created_at",        models.DateTimeField(auto_now_add=True)),
                ("camera", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="analytics_events",
                    to="cameras.camera",
                )),
                ("configuration", models.ForeignKey(
                    null=True, on_delete=django.db.models.deletion.SET_NULL,
                    related_name="events",
                    to="video_analytics.analyticsconfiguration",
                )),
                ("reviewed_by", models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="reviewed_analytics_events",
                    to=settings.AUTH_USER_MODEL,
                )),
                # incident FK added in Stage 6 migration (incidents app not yet built)
            ],
            options={"verbose_name": "analytics event", "ordering": ["-occurred_at"]},
        ),
        migrations.AddIndex(model_name="analyticsevent",
            index=models.Index(fields=["camera", "-occurred_at"],    name="ae_cam_time_idx")),
        migrations.AddIndex(model_name="analyticsevent",
            index=models.Index(fields=["review_status", "-occurred_at"], name="ae_status_time_idx")),
        migrations.AddIndex(model_name="analyticsevent",
            index=models.Index(fields=["task_type", "-occurred_at"], name="ae_task_time_idx")),
        migrations.AddIndex(model_name="analyticsevent",
            index=models.Index(fields=["review_status"], name="ae_pending_idx",
                               condition=models.Q(review_status="pending"))),
    ]
