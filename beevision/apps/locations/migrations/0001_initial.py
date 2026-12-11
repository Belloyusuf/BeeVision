import uuid
import django.db.models.deletion
try:
    import django.contrib.gis.db.models.fields as _gis_fields
    _PointField = _gis_fields.PointField
    _MultiPolygonField = _gis_fields.MultiPolygonField
except Exception:
    from django.db import models as _fb
    class _PointField(_fb.TextField):  # type: ignore[misc]
        def __init__(self, *a, srid=4326, geography=False, **kw): super().__init__(*a, **kw)
    class _MultiPolygonField(_fb.TextField):  # type: ignore[misc]
        def __init__(self, *a, srid=4326, geography=False, **kw): super().__init__(*a, **kw)
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("organizations", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Location",
            fields=[
                ("id",           models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("name",         models.CharField(max_length=200, verbose_name="name")),
                ("level",        models.CharField(max_length=10, choices=[
                    ("country", "Country"),
                    ("region",  "Region"),
                    ("state",   "State"),
                    ("site",    "Site"),
                ], verbose_name="level")),
                ("code",         models.CharField(blank=True, max_length=30, verbose_name="code")),
                ("address",      models.TextField(blank=True, verbose_name="address")),
                ("point",        _PointField(
                    blank=True, null=True, srid=4326, verbose_name="point coordinates"
                )),
                ("boundary",     _MultiPolygonField(
                    blank=True, null=True, srid=4326, verbose_name="boundary"
                )),
                ("is_active",    models.BooleanField(default=True)),
                ("parent",       models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="children",
                    to="locations.location",
                    verbose_name="parent location",
                )),
                ("organization", models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="locations",
                    to="organizations.organization",
                    verbose_name="owning organization",
                )),
                ("created_at",   models.DateTimeField(auto_now_add=True)),
                ("updated_at",   models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "location",
                "verbose_name_plural": "locations",
                "ordering": ["level", "name"],
            },
        ),
        migrations.AddIndex(
            model_name="location",
            index=models.Index(fields=["level"], name="loc_level_idx"),
        ),
        migrations.AddIndex(
            model_name="location",
            index=models.Index(fields=["parent"], name="loc_parent_idx"),
        ),
        migrations.AddIndex(
            model_name="location",
            index=models.Index(fields=["organization"], name="loc_org_idx"),
        ),
    ]
