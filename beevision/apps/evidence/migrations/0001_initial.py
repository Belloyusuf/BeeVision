import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("investigations", "0001_initial"),
        ("incidents",      "0001_initial"),
        ("cameras",        "0002_add_gateway_fk"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="EvidenceItem",
            fields=[
                ("id",             models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("evidence_code",  models.CharField(max_length=30, unique=True)),
                ("description",    models.TextField()),
                ("media_type",     models.CharField(max_length=15, default="video_clip", choices=[
                    ("video_clip","Video Clip"),("image","Image"),("document","Document"),
                    ("data_export","Data Export"),("other","Other"),
                ])),
                ("capture_started_at", models.DateTimeField(blank=True, null=True)),
                ("capture_ended_at",   models.DateTimeField(blank=True, null=True)),
                ("uploaded_at",        models.DateTimeField(auto_now_add=True)),
                ("storage_key",        models.CharField(max_length=500)),
                ("file_size_bytes",    models.BigIntegerField(default=0)),
                ("sha256",             models.CharField(max_length=64)),
                ("retention_class",    models.CharField(max_length=15, default="standard", choices=[
                    ("case_active","Case Active"),("case_closed","Case Closed"),
                    ("standard","Standard (90 days)"),("extended","Extended"),
                ])),
                ("retention_until",    models.DateTimeField(blank=True, db_index=True, null=True)),
                ("current_version",    models.PositiveSmallIntegerField(default=1)),
                ("case",           models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="evidence_items", to="investigations.investigationcase")),
                ("incident",       models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="evidence_items", to="incidents.incident")),
                ("source_camera",  models.ForeignKey(blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="evidence_items", to="cameras.camera")),
                ("uploaded_by",    models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                    related_name="uploaded_evidence", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "evidence item", "ordering": ["-uploaded_at"]},
        ),
        migrations.AddIndex(model_name="evidenceitem", index=models.Index(fields=["case"],            name="ev_case_idx")),
        migrations.AddIndex(model_name="evidenceitem", index=models.Index(fields=["incident"],        name="ev_inc_idx")),
        migrations.AddIndex(model_name="evidenceitem", index=models.Index(fields=["retention_until"], name="ev_ret_idx")),

        migrations.CreateModel(
            name="EvidenceCustodyRecord",
            fields=[
                ("id",          models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("action",      models.CharField(max_length=25, choices=[
                    ("uploaded","Uploaded"),("accessed","Accessed"),("transferred","Transferred"),
                    ("exported","Exported"),("verified","Integrity Verified"),
                    ("retention_applied","Retention Applied"),
                    ("deletion_requested","Deletion Requested"),
                    ("deletion_approved","Deletion Approved"),("deleted","Deleted"),
                ])),
                ("performed_at",       models.DateTimeField(auto_now_add=True)),
                ("from_party",         models.CharField(blank=True, max_length=200)),
                ("to_party",           models.CharField(blank=True, max_length=200)),
                ("purpose",            models.CharField(blank=True, max_length=300)),
                ("integrity_verified", models.BooleanField(default=False)),
                ("detail",             models.JSONField(blank=True, default=dict)),
                ("evidence", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                    related_name="custody_records", to="evidence.evidenceitem")),
                ("actor",    models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "custody record", "ordering": ["performed_at"]},
        ),

        migrations.CreateModel(
            name="EvidenceExport",
            fields=[
                ("id",                models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("reason",            models.CharField(max_length=300)),
                ("format",            models.CharField(max_length=20, default="original")),
                ("exported_at",       models.DateTimeField(auto_now_add=True)),
                ("watermark_applied", models.BooleanField(default=False)),
                ("file_hash",         models.CharField(blank=True, max_length=64)),
                ("evidence",    models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                    related_name="exports", to="evidence.evidenceitem")),
                ("exported_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "evidence export", "ordering": ["-exported_at"]},
        ),
    ]
