"""
Management command: seed_locations

Creates the Jigawa State location hierarchy used by BeeVision:
  Nigeria → Jigawa State → [Dutse, Hadejia, Gumel, Kazaure, ...]

Safe to run multiple times — uses get_or_create throughout.

Usage:
    python manage.py seed_locations
    python manage.py seed_locations --clear  # wipe and re-seed
"""

from django.core.management.base import BaseCommand
from django.contrib.gis.geos import Point

from beevision.apps.locations.models import Location, LocationLevel
from beevision.apps.organizations.models import Organization


# ---------------------------------------------------------------------------
# Location data
# ---------------------------------------------------------------------------

LOCATIONS = [
    # (name, code, level, parent_code, lat, lon)
    ("Nigeria",        "NG",             "country",  None,    9.0820,  8.6753),
    ("Jigawa State",   "NG-JI",          "state",    "NG",    12.1731, 9.3601),

    # LGA headquarters (site level — cameras assigned here)
    ("Dutse",          "NG-JI-DUTSE",    "site",     "NG-JI", 11.6973, 9.3418),
    ("Hadejia",        "NG-JI-HADEJIA",  "site",     "NG-JI", 12.4557, 10.0444),
    ("Gumel",          "NG-JI-GUMEL",    "site",     "NG-JI", 12.6291, 9.3883),
    ("Kazaure",        "NG-JI-KAZAURE",  "site",     "NG-JI", 12.6726, 8.4192),
    ("Birnin Kudu",    "NG-JI-BK",       "site",     "NG-JI", 11.4532, 9.4817),
    ("Ringim",         "NG-JI-RINGIM",   "site",     "NG-JI", 12.1521, 9.1570),
    ("Jahun",          "NG-JI-JAHUN",    "site",     "NG-JI", 11.9617, 9.6126),
    ("Kiyawa",         "NG-JI-KIYAWA",   "site",     "NG-JI", 12.0411, 9.9252),
]


class Command(BaseCommand):
    help = "Seed Jigawa State location hierarchy (Nigeria → Jigawa → LGA sites)"

    def add_arguments(self, parser):
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Delete existing seeded locations before re-creating them.",
        )

    def handle(self, *args, **options):
        if options["clear"]:
            codes = [row[1] for row in LOCATIONS]
            deleted, _ = Location.objects.filter(code__in=codes).delete()
            self.stdout.write(self.style.WARNING(f"Deleted {deleted} existing location(s)."))

        # Build a code → Location map as we go
        created_map: dict[str, Location] = {}
        created = 0
        updated = 0

        for name, code, level, parent_code, lat, lon in LOCATIONS:
            parent = created_map.get(parent_code) if parent_code else None

            # Try to find an existing record by code first
            try:
                loc = Location.objects.get(code=code)
                loc.name   = name
                loc.level  = level
                loc.parent = parent
                loc.point  = Point(lon, lat, srid=4326)
                loc.save()
                updated += 1
            except Location.DoesNotExist:
                loc = Location.objects.create(
                    name=name,
                    code=code,
                    level=level,
                    parent=parent,
                    point=Point(lon, lat, srid=4326),
                    is_active=True,
                )
                created += 1

            created_map[code] = loc
            self.stdout.write(f"  {'Created' if created else 'Updated':7} → {name} ({code})")

        self.stdout.write(self.style.SUCCESS(
            f"\nDone. {created} created, {updated} updated."
        ))
        self.stdout.write(
            "\nLocation codes to use when registering cameras:\n" +
            "\n".join(f"  {code}" for _, code, level, _, _, _ in LOCATIONS if level == "site")
        )
