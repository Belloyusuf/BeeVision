import uuid
try:
    import django.contrib.gis.db.models.fields as _gis_fields
    _PointField = _gis_fields.PointField
except Exception:
    from django.db import models as _fallback
    class _PointField(_fallback.TextField):  # type: ignore[misc]
        def __init__(self, *a, srid=4326, geography=False, **kw): super().__init__(*a, **kw)
    _gis_fields = type("_gis_fields", (), {"PointField": _PointField})()  # type: ignore
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("organizations", "0001_initial"),
        ("locations",     "0001_initial"),
        # gateways dependency added in a later migration (circular dep avoidance)
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Camera",
            fields=[
                ("id",          models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("code",        models.CharField(max_length=30, unique=True, verbose_name="camera code")),
                ("name",        models.CharField(max_length=200, verbose_name="name")),
                ("manufacturer",models.CharField(blank=True, max_length=100, verbose_name="manufacturer")),
                ("model",       models.CharField(blank=True, max_length=100, verbose_name="model")),
                ("serial_number",models.CharField(blank=True, max_length=100, verbose_name="serial number")),
                ("primary_protocol", models.CharField(
                    max_length=10,
                    choices=[
                        ("onvif_t", "ONVIF Profile T"),
                        ("onvif_g", "ONVIF Profile G"),
                        ("rtsp",    "RTSP"),
                        ("mock",    "Mock (development only)"),
                        ("other",   "Other / Proprietary"),
                    ],
                    default="rtsp",
                    verbose_name="primary protocol",
                )),
                ("additional_protocols", models.CharField(blank=True, max_length=100, verbose_name="additional protocols")),
                ("status", models.CharField(
                    max_length=25,
                    choices=[
                        ("registered",            "Registered"),
                        ("discovered",            "Discovered"),
                        ("authorization_pending", "Authorization Pending"),
                        ("authorized",            "Authorized"),
                        ("connected",             "Connected"),
                        ("offline",               "Offline"),
                        ("unsupported",           "Unsupported"),
                        ("disabled",              "Disabled"),
                    ],
                    default="registered",
                    db_index=True,
                    verbose_name="status",
                )),
                ("coordinates", _PointField(
                    blank=True, null=True, srid=4326, verbose_name="coordinates"
                )),
                ("recording_capable",   models.BooleanField(default=False, verbose_name="recording capable")),
                ("install_date",        models.DateField(blank=True, null=True, verbose_name="install date")),
                ("authorized_at",       models.DateTimeField(blank=True, null=True)),
                ("authorization_reference", models.CharField(blank=True, max_length=100)),
                ("last_successful_connection", models.DateTimeField(blank=True, null=True)),
                ("notes",    models.TextField(blank=True, verbose_name="notes")),
                ("is_active",models.BooleanField(default=True, verbose_name="active")),
                ("authorized_by", models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="authorized_cameras",
                    to=settings.AUTH_USER_MODEL,
                    verbose_name="authorized by",
                )),
                ("organization", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="cameras",
                    to="organizations.organization",
                    verbose_name="organization",
                )),
                ("location", models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="cameras",
                    to="locations.location",
                    verbose_name="location",
                )),
                # gateway FK added in cameras/migrations/0002 after gateways app exists
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "camera", "verbose_name_plural": "cameras", "ordering": ["code"]},
        ),
        migrations.AddIndex(model_name="camera", index=models.Index(fields=["status"],       name="cam_status_idx")),
        migrations.AddIndex(model_name="camera", index=models.Index(fields=["organization"], name="cam_org_idx")),
        migrations.AddIndex(model_name="camera", index=models.Index(fields=["location"],     name="cam_loc_idx")),

        migrations.CreateModel(
            name="CameraCredential",
            fields=[
                ("id",                 models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("username",           models.CharField(blank=True, max_length=100, verbose_name="username")),
                ("password_encrypted", models.BinaryField(verbose_name="encrypted password")),
                ("rtsp_url",           models.TextField(blank=True, verbose_name="RTSP URL")),
                ("onvif_device_url",   models.TextField(blank=True, verbose_name="ONVIF device service URL")),
                ("http_port",          models.PositiveIntegerField(default=80, verbose_name="HTTP port")),
                ("camera", models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="credential",
                    to="cameras.camera",
                    verbose_name="camera",
                )),
                ("updated_by", models.ForeignKey(
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="updated_credentials",
                    to=settings.AUTH_USER_MODEL,
                )),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "camera credential"},
        ),

        migrations.CreateModel(
            name="CameraHealthCheck",
            fields=[
                ("id",                models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("checked_at",        models.DateTimeField(default=django.utils.timezone.now, db_index=True)),
                ("is_reachable",      models.BooleanField()),
                ("stream_resolution", models.CharField(blank=True, max_length=20)),
                ("fps_reported",      models.PositiveSmallIntegerField(blank=True, null=True)),
                ("packet_loss_pct",   models.DecimalField(blank=True, decimal_places=2, max_digits=5, null=True)),
                ("status", models.CharField(max_length=10, choices=[
                    ("ok", "OK"), ("degraded", "Degraded"), ("offline", "Offline")
                ])),
                ("detail", models.JSONField(blank=True, default=dict)),
                ("camera", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="health_checks",
                    to="cameras.camera",
                )),
            ],
            options={"verbose_name": "camera health check", "ordering": ["-checked_at"]},
        ),
        migrations.AddIndex(
            model_name="camerahealthcheck",
            index=models.Index(fields=["camera", "-checked_at"], name="health_cam_time_idx"),
        ),
    ]
