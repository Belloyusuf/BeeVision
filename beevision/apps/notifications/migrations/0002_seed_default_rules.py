"""Seed default notification rules. Idempotent."""
from django.db import migrations


def seed_rules(apps, schema_editor):
    from beevision.apps.notifications.services import seed_default_notification_rules
    seed_default_notification_rules()


def remove_rules(apps, schema_editor):
    NotificationRule = apps.get_model("notifications", "NotificationRule")
    from beevision.apps.notifications.services import DEFAULT_RULES
    names = [r["name"] for r in DEFAULT_RULES]
    NotificationRule.objects.filter(name__in=names).delete()


class Migration(migrations.Migration):
    dependencies = [("notifications", "0001_initial")]
    operations = [migrations.RunPython(seed_rules, reverse_code=remove_rules)]
