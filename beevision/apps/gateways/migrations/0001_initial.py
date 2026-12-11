import uuid
try:
    import django.contrib.gis.db.models.fields as _gis_fields
    _PointField = _gis_fields.PointField
except Exception:
    from django.db import models as _fallback
    class _PointField(_fallback.TextField):  # type: ignore[misc]
        def __init__(self, *a, srid=4326, geography=False, **kw): super().__init__(*a, **kw)
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("organizations", "0001_initial"),
        ("locations",     "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Gateway",
            fields=[
                ("id",                models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("name",             models.CharField(max_length=200, verbose_name="name")),
                ("code",             models.CharField(max_length=20, unique=True, verbose_name="code")),
                ("coordinates",      _PointField(blank=True, null=True, srid=4326, verbose_name="coordinates")),
                ("api_token_hash",   models.CharField(help_text="SHA-256 hex digest of the gateway API token. Never store plaintext.", max_length=128, verbose_name="API token hash")),
                ("status",           models.CharField(choices=[
                    ("pending", "Pending"), ("active", "Active"),
                    ("disconnected", "Disconnected"), ("disabled", "Disabled")
                ], default="pending", db_index=True, max_length=15)),
                ("last_heartbeat_at", models.DateTimeField(blank=True, null=True, verbose_name="last heartbeat")),
                ("firmware_version", models.CharField(blank=True, max_length=50, verbose_name="firmware version")),
                ("config",           models.JSONField(blank=True, default=dict, verbose_name="configuration")),
                ("notes",            models.TextField(blank=True)),
                ("is_active",        models.BooleanField(default=True)),
                ("created_at",       models.DateTimeField(auto_now_add=True)),
                ("updated_at",       models.DateTimeField(auto_now=True)),
                ("organization",    models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="gateways",
                    to="organizations.organization",
                    verbose_name="organization",
                )),
                ("location",        models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="gateways",
                    to="locations.location",
                    verbose_name="location",
                )),
                ("registered_by",   models.ForeignKey(
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="registered_gateways",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                "verbose_name": "gateway",
                "verbose_name_plural": "gateways",
                "ordering": ["code"],
            },
        ),
        migrations.AddIndex(model_name="gateway", index=models.Index(fields=["status"],       name="gw_status_idx")),
        migrations.AddIndex(model_name="gateway", index=models.Index(fields=["organization"], name="gw_org_idx")),

        migrations.CreateModel(
            name="GatewaySyncEvent",
            fields=[
                ("id",           models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("event_type",   models.CharField(max_length=50)),
                ("payload",     models.JSONField(default=dict)),
                ("occurred_at",  models.DateTimeField()),
                ("synced_at",    models.DateTimeField(blank=True, null=True)),
                ("processed",    models.BooleanField(db_index=True, default=False)),
                ("gateway",     models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="sync_events",
                    to="gateways.gateway",
                )),
            ],
            options={
                "verbose_name": "gateway sync event",
                "ordering": ["occurred_at"],
            },
        ),
        migrations.AddIndex(
            model_name="gatewaysyncevent",
            index=models.Index(fields=["gateway", "processed"], name="gwsync_gw_proc_idx"),
        ),
    ]
