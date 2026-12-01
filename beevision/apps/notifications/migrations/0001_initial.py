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
            name="NotificationRule",
            fields=[
                ("id",           models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("name",         models.CharField(max_length=100, unique=True)),
                ("event_type",   models.CharField(max_length=30, db_index=True, choices=[
                    ("camera_offline","Camera Offline"),
                    ("gateway_disconnected","Gateway Disconnected"),
                    ("system_health","System Health Warning"),
                    ("ai_event","AI Analytics Event"),
                    ("incident_created","Incident Created"),
                    ("incident_updated","Incident Updated"),
                    ("evidence_uploaded","Evidence Uploaded"),
                ])),
                ("condition",     models.JSONField(blank=True, default=dict)),
                ("role_targets",  models.JSONField(blank=True, default=list)),
                ("org_targets",   models.JSONField(blank=True, default=list)),
                ("channels",      models.JSONField(default=list)),
                ("is_active",     models.BooleanField(default=True, db_index=True)),
                ("created_at",    models.DateTimeField(auto_now_add=True)),
                ("updated_at",    models.DateTimeField(auto_now=True)),
            ],
            options={"verbose_name": "notification rule", "ordering": ["event_type","name"]},
        ),

        migrations.CreateModel(
            name="Notification",
            fields=[
                ("id",             models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False, serialize=False)),
                ("channel",        models.CharField(max_length=10, choices=[("in_app","In-App"),("email","Email")])),
                ("subject",        models.CharField(max_length=200)),
                ("body",           models.TextField()),
                ("event_type",     models.CharField(max_length=30, db_index=True)),
                ("event_data",     models.JSONField(blank=True, default=dict)),
                ("created_at",     models.DateTimeField(auto_now_add=True, db_index=True)),
                ("delivered_at",   models.DateTimeField(blank=True, null=True)),
                ("read_at",        models.DateTimeField(blank=True, null=True)),
                ("delivery_error", models.CharField(blank=True, max_length=300)),
                ("rule",      models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL,
                    related_name="notifications", to="notifications.notificationrule")),
                ("recipient", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                    related_name="notifications", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "notification", "ordering": ["-created_at"]},
        ),
        migrations.AddIndex(model_name="notification",
            index=models.Index(fields=["recipient","-created_at"], name="notif_user_time_idx")),
        migrations.AddIndex(model_name="notification",
            index=models.Index(fields=["recipient","read_at"],    name="notif_user_read_idx")),
    ]
