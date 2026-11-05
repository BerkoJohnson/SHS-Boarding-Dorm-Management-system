import os

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Apply pending migrations to the production Neon database."

    def handle(self, *args, **options):
        if (
            os.environ.get("DJANGO_SETTINGS_MODULE")
            != "schoolsystem.settings.production"
        ):
            raise CommandError(
                "Run this command with --settings=schoolsystem.settings.production."
            )
        if getattr(settings, "DATABASE_PROFILE", None) != "neon":
            raise CommandError(
                "Production settings must use DATABASE_PROFILE='neon'."
            )
        database_host = str(settings.DATABASES["default"]["HOST"]).lower()
        if "pooler" in database_host:
            raise CommandError(
                "Use the direct Neon endpoint in PGHOST; pooled endpoints do not "
                "preserve schema routing."
            )

        if settings.TENANCY_ENABLED:
                call_command("migrate", schemas=["public"])
                call_command("migrate", dynamic_schemas=True)
        else:
            call_command("migrate")
