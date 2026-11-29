"""
Seed the analytics model registry with initial stub registrations.
Idempotent — safe to re-run after adding new stub definitions.
"""

from django.db import migrations


def seed_registry(apps, schema_editor):
    from beevision.apps.video_analytics.model_stubs import INITIAL_MODELS

    AnalyticsModel = apps.get_model("video_analytics", "AnalyticsModel")
    created = 0
    for defn in INITIAL_MODELS:
        _, was_created = AnalyticsModel.objects.get_or_create(
            identifier=defn["identifier"],
            version=defn["version"],
            defaults={
                "task_type":          defn["task_type"],
                "description":        defn["description"],
                "evaluation_metrics": defn["evaluation_metrics"],
                "artifact_uri":       defn["artifact_uri"],
                "requires_gpu":       defn["requires_gpu"],
                "config_schema":      defn["config_schema"],
                "deployment_status":  "registered",
            },
        )
        if was_created:
            created += 1


def remove_registry(apps, schema_editor):
    AnalyticsModel = apps.get_model("video_analytics", "AnalyticsModel")
    from beevision.apps.video_analytics.model_stubs import INITIAL_MODELS
    ids = [(m["identifier"], m["version"]) for m in INITIAL_MODELS]
    for ident, ver in ids:
        AnalyticsModel.objects.filter(identifier=ident, version=ver).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("video_analytics", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_registry, reverse_code=remove_registry),
    ]
