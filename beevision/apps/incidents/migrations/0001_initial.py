import uuid
try:
    import django.contrib.gis.db.models.fields as _gis_fields
    _PointField = _gis_fields.PointField
except Exception:
    from django.db import models as _fallback
    class _PointField(_fallback.TextField):  # type: ignore[misc]
        def __init__(self, *a, srid=4326, geography=False, **kw): super().__init__(*a, **kw)
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("organizations", "0001_initial"),
        ("locations",     "0001_initial"),
        ("video_management", "0001_initial"),
        ("cameras",       "0002_add_gateway_fk"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Incident",
            fields=[
                ("id",          models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("reference",   models.CharField(max_length=30, unique=True)),
                ("category",    models.CharField(max_length=20, db_index=True, choices=[
                    ("intrusion","Intrusion"),("theft","Theft"),("vandalism","Vandalism"),
                    ("traffic","Traffic Incident"),("public_safety","Public Safety"),
                    ("suspicious","Suspicious Activity"),("technical","Technical Fault"),("other","Other"),
                ])),
                ("severity",    models.CharField(max_length=10, db_index=True, choices=[
                    ("low","Low"),("medium","Medium"),("high","High"),("critical","Critical"),
                ])),
                ("title",       models.CharField(max_length=200)),
                ("description", models.TextField()),
                ("occurred_at", models.DateTimeField()),
                ("status",      models.CharField(max_length=15, default="open", db_index=True, choices=[
                    ("open","Open"),("in_progress","In Progress"),("escalated","Escalated"),
                    ("resolved","Resolved"),("closed","Closed"),
                ])),
                ("resolved_at",        models.DateTimeField(blank=True, null=True)),
                ("resolution_summary", models.TextField(blank=True)),
                ("coordinates", _PointField(blank=True, null=True, srid=4326)),
                ("created_at",  models.DateTimeField(auto_now_add=True)),
                ("updated_at",  models.DateTimeField(auto_now=True)),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                    related_name="incidents", to="organizations.organization")),
                ("location",    models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="incidents", to="locations.location")),
                ("assigned_to", models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="assigned_incidents", to=settings.AUTH_USER_MODEL)),
                ("created_by",  models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                    related_name="created_incidents", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "incident", "ordering": ["-created_at"]},
        ),
        migrations.AddIndex(model_name="incident", index=models.Index(fields=["status","-created_at"], name="inc_status_time_idx")),
        migrations.AddIndex(model_name="incident", index=models.Index(fields=["organization","-created_at"], name="inc_org_time_idx")),
        migrations.AddIndex(model_name="incident", index=models.Index(fields=["category"], name="inc_cat_idx")),
        migrations.AddIndex(model_name="incident", index=models.Index(fields=["severity"], name="inc_sev_idx")),

        migrations.CreateModel(
            name="IncidentCamera",
            fields=[
                ("id",       models.AutoField(primary_key=True, serialize=False)),
                ("added_at", models.DateTimeField(auto_now_add=True)),
                ("incident", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="incidents.incident")),
                ("camera",   models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="cameras.camera")),
                ("added_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={"unique_together": {("incident", "camera")}},
        ),

        migrations.CreateModel(
            name="IncidentRecording",
            fields=[
                ("id",       models.AutoField(primary_key=True, serialize=False)),
                ("added_at", models.DateTimeField(auto_now_add=True)),
                ("incident",   models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="incidents.incident")),
                ("recording",  models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="video_management.recording")),
                ("added_by",   models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={"unique_together": {("incident", "recording")}},
        ),

        migrations.AddField(
            model_name="incident",
            name="cameras",
            field=models.ManyToManyField(blank=True, through="incidents.IncidentCamera", to="cameras.camera"),
        ),
        migrations.AddField(
            model_name="incident",
            name="recordings",
            field=models.ManyToManyField(blank=True, through="incidents.IncidentRecording", to="video_management.recording"),
        ),

        migrations.CreateModel(
            name="IncidentNote",
            fields=[
                ("id",         models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("body",       models.TextField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("incident",   models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notes", to="incidents.incident")),
                ("author",     models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["created_at"]},
        ),

        migrations.CreateModel(
            name="IncidentActivityLog",
            fields=[
                ("id",         models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("action",     models.CharField(max_length=60)),
                ("detail",     models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("incident",   models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="activity_log", to="incidents.incident")),
                ("actor",      models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["created_at"]},
        ),
    ]
