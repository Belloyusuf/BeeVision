import uuid
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("organizations", "0001_initial"),
        ("incidents",     "0001_initial"),
        ("cameras",       "0002_add_gateway_fk"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="InvestigationCase",
            fields=[
                ("id",        models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("reference", models.CharField(max_length=30, unique=True)),
                ("title",     models.CharField(max_length=200)),
                ("summary",   models.TextField(blank=True)),
                ("status",    models.CharField(max_length=15, default="open", db_index=True, choices=[
                    ("open","Open"),("under_review","Under Review"),("closed","Closed"),("archived","Archived"),
                ])),
                ("opened_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("closed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at",models.DateTimeField(auto_now_add=True)),
                ("updated_at",models.DateTimeField(auto_now=True)),
                ("organization",      models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="cases", to="organizations.organization")),
                ("incident",          models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="cases", to="incidents.incident")),
                ("lead_investigator", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="led_cases", to=settings.AUTH_USER_MODEL)),
                ("created_by",        models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="created_cases", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "investigation case", "ordering": ["-created_at"]},
        ),
        migrations.AddIndex(model_name="investigationcase", index=models.Index(fields=["status","-created_at"], name="case_status_time_idx")),
        migrations.AddIndex(model_name="investigationcase", index=models.Index(fields=["organization"], name="case_org_idx")),

        migrations.CreateModel(
            name="CaseCamera",
            fields=[
                ("id",         models.AutoField(primary_key=True, serialize=False)),
                ("start_time", models.DateTimeField()),
                ("end_time",   models.DateTimeField()),
                ("added_at",   models.DateTimeField(auto_now_add=True)),
                ("case",    models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="case_cameras", to="investigations.investigationcase")),
                ("camera",  models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="cameras.camera")),
                ("added_by",models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "case camera", "unique_together": {("case","camera")}},
        ),

        migrations.CreateModel(
            name="CaseInvestigator",
            fields=[
                ("id",       models.AutoField(primary_key=True, serialize=False)),
                ("added_at", models.DateTimeField(auto_now_add=True)),
                ("case",         models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="investigations.investigationcase")),
                ("investigator", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
                ("added_by",     models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="added_investigators", to=settings.AUTH_USER_MODEL)),
            ],
            options={"unique_together": {("case","investigator")}},
        ),

        migrations.AddField(
            model_name="investigationcase",
            name="cameras",
            field=models.ManyToManyField(blank=True, through="investigations.CaseCamera", to="cameras.camera"),
        ),
        migrations.AddField(
            model_name="investigationcase",
            name="investigators",
            field=models.ManyToManyField(blank=True, through="investigations.CaseInvestigator",
                through_fields=("case", "investigator"),
                related_name="investigation_cases", to=settings.AUTH_USER_MODEL),
        ),

        migrations.CreateModel(
            name="CaseNote",
            fields=[
                ("id",         models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("body",       models.TextField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("case",   models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notes", to="investigations.investigationcase")),
                ("author", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["created_at"]},
        ),

        migrations.CreateModel(
            name="CaseApproval",
            fields=[
                ("id",         models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("decision",   models.CharField(max_length=20, choices=[
                    ("approved","Approved"),("rejected","Rejected"),("changes_requested","Changes Requested"),
                ])),
                ("note",       models.TextField(blank=True)),
                ("decided_at", models.DateTimeField(auto_now_add=True)),
                ("case",     models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="approvals", to="investigations.investigationcase")),
                ("approver", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-decided_at"]},
        ),
    ]
