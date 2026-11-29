"""
camera_connectors has no Django models — it is a service-only app.
This empty migration satisfies the migration graph so the app is
recognized as managed by the migration framework.
"""

from django.db import migrations


class Migration(migrations.Migration):

    initial = True
    dependencies = []
    operations = []
