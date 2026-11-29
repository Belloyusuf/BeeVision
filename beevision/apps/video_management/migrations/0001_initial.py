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
        # --- StreamProfileConfig ---
        migrations.CreateModel(
            name="StreamProfileConfig",
            fields=[
                ("id",            models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("name",          models.CharField(max_length=100, unique=True, verbose_name="name")),
                ("source",        models.CharField(max_length=5, default="main",
                                   choices=[("main", "Main stream"), ("sub", "Sub stream")])),
                ("width",         models.PositiveSmallIntegerField(default=1920)),
                ("height",        models.PositiveSmallIntegerField(default=1080)),
                ("fps",           models.PositiveSmallIntegerField(default=25)),
                ("bitrate_kbps",  models.PositiveIntegerField(default=2000)),
                ("codec",         models.CharField(max_length=5, default="h264",
                                   choices=[("h264", "H.264"), ("h265", "H.265")])),
                ("gop_frames",    models.PositiveSmallIntegerField(default=50)),
                ("is_active",     models.BooleanField(default=True)),
                ("created_at",    models.DateTimeField(auto_now_add=True)),
                ("updated_at",    models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "stream profile config", "ordering": ["name"]},
        ),

        # --- CameraLayout ---
        migrations.CreateModel(
            name="CameraLayout",
            fields=[
                ("id",          models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("name",        models.CharField(max_length=100, verbose_name="layout name")),
                ("grid",        models.CharField(max_length=5, default="2x2",
                                 choices=[("1x1","1×1 (single)"), ("2x2","2×2 (4 cameras)"),
                                          ("2x3","2×3 (6 cameras)"), ("3x3","3×3 (9 cameras)"),
                                          ("4x4","4×4 (16 cameras)")])),
                ("cameras",     models.JSONField(default=list, verbose_name="camera UUIDs")),
                ("is_default",  models.BooleanField(default=False)),
                ("created_at",  models.DateTimeField(auto_now_add=True)),
                ("updated_at",  models.DateTimeField(auto_now=True)),
                ("user", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="camera_layouts",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={"verbose_name": "camera layout", "ordering": ["-is_default", "name"]},
        ),
        migrations.AddConstraint(
            model_name="cameralayout",
            constraint=models.UniqueConstraint(
                condition=models.Q(is_default=True),
                fields=["user", "is_default"],
                name="unique_default_layout_per_user",
            ),
        ),

        # --- Recording ---
        migrations.CreateModel(
            name="Recording",
            fields=[
                ("id",               models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("started_at",       models.DateTimeField(db_index=True, verbose_name="recording start")),
                ("ended_at",         models.DateTimeField(blank=True, null=True, verbose_name="recording end")),
                ("storage_key",      models.CharField(max_length=500, verbose_name="storage key")),
                ("file_size_bytes",  models.BigIntegerField(default=0)),
                ("codec",            models.CharField(max_length=5, default="h264",
                                      choices=[("h264", "H.264"), ("h265", "H.265")])),
                ("resolution",       models.CharField(blank=True, max_length=20)),
                ("fps",              models.PositiveSmallIntegerField(blank=True, null=True)),
                ("sha256",           models.CharField(blank=True, max_length=64)),
                ("retention_until",  models.DateTimeField(blank=True, db_index=True, null=True)),
                ("created_at",       models.DateTimeField(auto_now_add=True)),
                ("camera", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="recordings",
                    to="cameras.camera",
                    verbose_name="camera",
                )),
            ],
            options={"verbose_name": "recording", "ordering": ["-started_at"]},
        ),
        migrations.AddIndex(model_name="recording",
            index=models.Index(fields=["camera", "-started_at"], name="rec_cam_time_idx")),
        migrations.AddIndex(model_name="recording",
            index=models.Index(fields=["retention_until"], name="rec_retention_idx")),
    ]
