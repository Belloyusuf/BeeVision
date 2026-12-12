"""
Management command: register_camera

Quickly register a DSS camera from the command line.
Handles: create record → set credentials → submit authorization → approve.

Usage:
    python manage.py register_camera \\
        --code ABJ-CENTRAL-0001 \\
        --name "Dutse Market Camera 1" \\
        --location NG-JI-DUTSE \\
        --protocol rtsp \\
        --rtsp-url rtsp://192.168.10.5:554/stream1 \\
        --username admin \\
        --password <password> \\
        --organization DSS-JI \\
        --auto-authorize

Arguments:
    --code          Camera unique code (required)
    --name          Human readable name (required)
    --location      Location code e.g. NG-JI-DUTSE (required)
    --protocol      rtsp | onvif_t | mock  (default: rtsp)
    --rtsp-url      Full RTSP stream URL
    --onvif-url     ONVIF device service URL
    --username      Camera username
    --password      Camera password (will be encrypted at rest)
    --organization  Organization code e.g. DSS-JI
    --lat           Latitude (optional — overrides location default)
    --lon           Longitude (optional)
    --auto-authorize  Set status to authorized immediately (skips pending)
    --superuser     Username of the superuser to act as (default: admin)
"""

from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model

User = get_user_model()


class Command(BaseCommand):
    help = "Register a camera with credentials in one command"

    def add_arguments(self, parser):
        parser.add_argument("--code",          required=True)
        parser.add_argument("--name",          required=True)
        parser.add_argument("--location",      required=True, help="Location code e.g. NG-JI-DUTSE")
        parser.add_argument("--protocol",      default="rtsp", choices=["rtsp", "onvif_t", "onvif_g", "mock"])
        parser.add_argument("--rtsp-url",      default="")
        parser.add_argument("--onvif-url",     default="")
        parser.add_argument("--username",      default="admin")
        parser.add_argument("--password",      default="")
        parser.add_argument("--http-port",     default=80, type=int)
        parser.add_argument("--organization",  required=True, help="Organization code e.g. DSS-JI")
        parser.add_argument("--lat",           type=float, default=None)
        parser.add_argument("--lon",           type=float, default=None)
        parser.add_argument("--manufacturer",  default="")
        parser.add_argument("--model",         default="")
        parser.add_argument("--auto-authorize", action="store_true",
                            help="Immediately authorize without manual review step")
        parser.add_argument("--superuser",     default="admin")

    def handle(self, *args, **options):
        from beevision.apps.locations.models import Location
        from beevision.apps.organizations.models import Organization
        from beevision.apps.cameras.models import Camera, CameraStatus
        from beevision.apps.cameras.services import (
            set_camera_credentials, submit_authorization_request, approve_authorization
        )

        # --- Resolve actor ---
        try:
            actor = User.objects.get(username=options["superuser"])
        except User.DoesNotExist:
            actor = User.objects.filter(is_superuser=True).first()
            if not actor:
                raise CommandError("No superuser found. Create one with createsuperuser first.")
            self.stdout.write(self.style.WARNING(f"User '{options['superuser']}' not found. Using '{actor.username}'."))

        # --- Resolve location ---
        try:
            location = Location.objects.get(code=options["location"])
        except Location.DoesNotExist:
            raise CommandError(
                f"Location '{options['location']}' not found. "
                "Run: python manage.py seed_locations"
            )

        # --- Resolve organization ---
        try:
            organization = Organization.objects.get(code=options["organization"])
        except Organization.DoesNotExist:
            raise CommandError(
                f"Organization '{options['organization']}' not found. "
                "Create it in the Django admin first."
            )

        # --- Coordinates ---
        from django.contrib.gis.geos import Point
        if options["lat"] and options["lon"]:
            coordinates = Point(options["lon"], options["lat"], srid=4326)
        elif location.point:
            coordinates = location.point
        else:
            coordinates = None

        # --- Create camera ---
        camera, created = Camera.objects.get_or_create(
            code=options["code"],
            defaults={
                "name":          options["name"],
                "organization":  organization,
                "location":      location,
                "coordinates":   coordinates,
                "primary_protocol": options["protocol"],
                "manufacturer":  options["manufacturer"],
                "model":         options["model"],
                "status":        CameraStatus.REGISTERED,
            },
        )

        if not created:
            self.stdout.write(self.style.WARNING(f"Camera '{options['code']}' already exists — updating."))
            camera.name         = options["name"]
            camera.organization = organization
            camera.location     = location
            if coordinates:
                camera.coordinates = coordinates
            camera.save()

        self.stdout.write(f"  Camera: {camera.code} — {camera.name}")
        self.stdout.write(f"  Location: {location.name}  ({location.code})")

        # --- Set credentials ---
        if options["password"]:
            try:
                set_camera_credentials(
                    camera=camera,
                    actor=actor,
                    username=options["username"],
                    password=options["password"],
                    rtsp_url=options.get("rtsp_url") or options.get("rtsp-url", ""),
                    onvif_device_url=options.get("onvif_url") or options.get("onvif-url", ""),
                    http_port=options["http_port"],
                )
                self.stdout.write(self.style.SUCCESS("  Credentials stored (encrypted)."))
            except PermissionError as e:
                self.stdout.write(self.style.ERROR(f"  Credentials: {e}"))
        else:
            self.stdout.write(self.style.WARNING("  No password provided — credentials not set."))

        # --- Authorize ---
        if options["auto_authorize"]:
            submit_authorization_request(camera, actor, reference="CLI-REGISTRATION")
            approve_authorization(camera, actor, reference="CLI-AUTO-AUTHORIZED")
            self.stdout.write(self.style.SUCCESS(f"  Status: {camera.status} ✓"))
        else:
            submit_authorization_request(camera, actor, reference="CLI-REGISTRATION")
            self.stdout.write(self.style.WARNING(
                f"  Status: {camera.status} — pending authorization.\n"
                "  Approve in Django admin or run with --auto-authorize."
            ))

        self.stdout.write(self.style.SUCCESS(f"\nCamera '{camera.code}' registered successfully."))
