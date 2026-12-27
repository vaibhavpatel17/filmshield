import json
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.catalogue import services, wikidata
from apps.catalogue.models import Film, today


class Command(BaseCommand):
    help = "Import Kannada films from Wikidata now, then list recent releases."

    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path, help="Read a saved response instead.")
        parser.add_argument("--list-days", type=int, default=90)

    def handle(self, *args, file: Path | None, list_days: int, **options):
        since = today() - timedelta(days=settings.CATALOGUE_LOOKBACK_DAYS)
        try:
            payload = json.loads(file.read_text("utf-8")) if file else wikidata.fetch(since)
            counts = services.import_films(wikidata.parse(payload))
        except (wikidata.SourceError, OSError, ValueError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(", ".join(f"{name}: {n}" for name, n in counts.items()))

        recent = Film.objects.filter(
            release_date__range=(today() - timedelta(days=list_days), today())
        ).order_by("release_date")
        self.stdout.write(f"\n{recent.count()} releases in the last {list_days} days:")
        for film in recent:
            self.stdout.write(f"  {film.release_date}  {film.title}")
