import uuid
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Organization",
            fields=[
                ("id",         models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("name",       models.CharField(max_length=200, verbose_name="name")),
                ("code",       models.CharField(max_length=20, unique=True, verbose_name="code")),
                ("org_type",   models.CharField(max_length=20, choices=[
                    ("national",       "National"),
                    ("regional",       "Regional"),
                    ("state_command",  "State Command"),
                    ("unit",           "Unit"),
                ], verbose_name="organization type")),
                ("description", models.TextField(blank=True, verbose_name="description")),
                ("is_active",   models.BooleanField(default=True, verbose_name="active")),
                ("parent",      models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="children",
                    to="organizations.organization",
                    verbose_name="parent organization",
                )),
                ("created_at",  models.DateTimeField(auto_now_add=True)),
                ("updated_at",  models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "organization",
                "verbose_name_plural": "organizations",
                "ordering": ["org_type", "name"],
            },
        ),
        migrations.AddIndex(
            model_name="organization",
            index=models.Index(fields=["org_type"], name="org_type_idx"),
        ),
        migrations.AddIndex(
            model_name="organization",
            index=models.Index(fields=["parent"], name="org_parent_idx"),
        ),
    ]
