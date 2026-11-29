import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AuditRecord",
            fields=[
                ("id",             models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("occurred_at",    models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="occurred at")),
                ("actor_username", models.CharField(blank=True, max_length=150, verbose_name="actor username")),
                ("actor_ip",       models.GenericIPAddressField(blank=True, null=True, verbose_name="actor IP")),
                ("action",         models.CharField(db_index=True, max_length=60, verbose_name="action")),
                ("object_type",    models.CharField(blank=True, db_index=True, max_length=60, verbose_name="object type")),
                ("object_id",      models.UUIDField(blank=True, db_index=True, null=True, verbose_name="object ID")),
                ("object_repr",    models.CharField(blank=True, max_length=200, verbose_name="object representation")),
                ("detail",         models.JSONField(blank=True, default=dict, verbose_name="detail")),
                ("request_id",     models.CharField(blank=True, db_index=True, max_length=40, verbose_name="request ID")),
                ("actor", models.ForeignKey(
                    blank=True, null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="audit_records",
                    to=settings.AUTH_USER_MODEL,
                    verbose_name="actor",
                )),
            ],
            options={
                "verbose_name": "audit record",
                "verbose_name_plural": "audit records",
                "ordering": ["-occurred_at"],
            },
        ),
        migrations.AddIndex(model_name="auditrecord", index=models.Index(fields=["action"],                  name="audit_action_idx")),
        migrations.AddIndex(model_name="auditrecord", index=models.Index(fields=["actor"],                   name="audit_actor_idx")),
        migrations.AddIndex(model_name="auditrecord", index=models.Index(fields=["object_type", "object_id"],name="audit_obj_idx")),
        migrations.AddIndex(model_name="auditrecord", index=models.Index(fields=["-occurred_at", "action"],  name="audit_time_action_idx")),
    ]
