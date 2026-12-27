import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings

from apps.catalogue import services, wikidata
from apps.catalogue.models import today

logger = logging.getLogger(__name__)


@shared_task(
    name="catalogue.import_films",
    autoretry_for=(wikidata.SourceError,),
    retry_backoff=60,
    max_retries=4,
)
def import_films() -> dict:
    since = today() - timedelta(days=settings.CATALOGUE_LOOKBACK_DAYS)
    counts = dict(services.import_films(wikidata.parse(wikidata.fetch(since))))
    logger.info("Film import finished: %s", counts)
    return counts
