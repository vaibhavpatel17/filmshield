from datetime import date, timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


def today() -> date:
    """Release dates are Indian calendar dates."""
    return timezone.localdate(timezone=settings.RELEASE_TIME_ZONE)


class Precision(models.TextChoices):
    DAY = "day"
    MONTH = "month"
    YEAR = "year"


class ReleaseStatus(models.TextChoices):
    UNKNOWN = "unknown"  # no date, or only a month or year
    UPCOMING = "upcoming"
    RELEASE_WEEK = "release_week"
    RELEASED = "released"


class FilmQuerySet(models.QuerySet):
    def with_status(self, status: str):
        """The database form of Film.release_status."""
        dated = self.filter(release_date__isnull=False, date_precision=Precision.DAY)
        now = today()
        week_start = now - timedelta(days=settings.MONITORING_DAYS - 1)
        if status == ReleaseStatus.UPCOMING:
            return dated.filter(release_date__gt=now)
        if status == ReleaseStatus.RELEASE_WEEK:
            return dated.filter(release_date__range=(week_start, now))
        if status == ReleaseStatus.RELEASED:
            return dated.filter(release_date__lt=week_start)
        return self.exclude(pk__in=dated.values("pk"))


class Film(models.Model):
    title = models.CharField(max_length=200)
    title_kn = models.CharField(max_length=200, blank=True)
    aliases = models.JSONField(default=list, blank=True)
    directors = models.JSONField(default=list, blank=True)
    cast = models.JSONField(default=list, blank=True)
    release_date = models.DateField(null=True, blank=True)
    date_precision = models.CharField(max_length=5, choices=Precision, default=Precision.DAY)
    # Set when a person enters the date. Imports never overwrite it.
    date_locked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = FilmQuerySet.as_manager()

    class Meta:
        indexes = [models.Index(fields=["release_date"])]

    def __str__(self) -> str:
        return self.title

    @property
    def release_status(self) -> str:
        if self.release_date is None or self.date_precision != Precision.DAY:
            return ReleaseStatus.UNKNOWN
        age = (today() - self.release_date).days
        if age < 0:
            return ReleaseStatus.UPCOMING
        if age < settings.MONITORING_DAYS:
            return ReleaseStatus.RELEASE_WEEK
        return ReleaseStatus.RELEASED


class SourceRecord(models.Model):
    """What one source said about a film, and when. The basis for every imported fact."""

    film = models.ForeignKey(Film, on_delete=models.CASCADE, related_name="sources")
    source = models.CharField(max_length=30)
    external_id = models.CharField(max_length=100)
    url = models.URLField(max_length=300, blank=True)
    data = models.JSONField()
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["source", "external_id"], name="unique_source_record")
        ]
