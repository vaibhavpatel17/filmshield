from collections import Counter

from django.db import transaction

from apps.audit.services import record
from apps.catalogue.models import Film, SourceRecord
from apps.catalogue.wikidata import SourceFilm

SOURCE = "wikidata"
_COPIED = ("title", "title_kn", "aliases", "directors", "cast", "release_date", "date_precision")
_DATE_FIELDS = {"release_date", "date_precision"}


def _find_manual_entry(item: SourceFilm) -> Film | None:
    """A film a person added before the source knew it: same title and year."""
    if item.release_date is None:
        return None
    return (
        Film.objects.filter(title__iexact=item.title, release_date__year=item.release_date.year)
        .exclude(sources__source=SOURCE)
        .first()
    )


@transaction.atomic
def import_films(items: list[SourceFilm]) -> Counter:
    """Adds and updates. Never deletes: a film missing from a response stays."""
    counts: Counter = Counter(created=0, updated=0, unchanged=0)
    for item in items:
        known = SourceRecord.objects.filter(source=SOURCE, external_id=item.external_id)
        existing = known.select_related("film").first()
        film = existing.film if existing else _find_manual_entry(item)
        created = film is None
        if created:
            film = Film()
        changed = []
        for name in _COPIED:
            if film.date_locked and name in _DATE_FIELDS:
                continue
            value = getattr(item, name)
            # A blank from the source does not erase what we already have.
            if value and getattr(film, name) != value:
                setattr(film, name, value)
                changed.append(name)
        if created or changed:
            film.save()
        counts["created" if created else "updated" if changed else "unchanged"] += 1
        SourceRecord.objects.update_or_create(
            source=SOURCE,
            external_id=item.external_id,
            defaults={"film": film, "url": item.url, "data": item.as_data()},
        )
    if counts["created"] or counts["updated"]:
        record("catalogue.imported", metadata={"source": SOURCE, **counts})
    return counts
