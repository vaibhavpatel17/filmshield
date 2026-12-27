"""Kannada films from Wikidata (CC0 data). Everything returned is treated as untrusted."""

import json
import re
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import date

from django.conf import settings

ENDPOINT = "https://query.wikidata.org/sparql"  # fixed: never built from input
MAX_BYTES = 20 * 1024 * 1024
INDIA = "Q668"
_QID = re.compile(r"Q\d{1,12}")
_PRECISION = {"11": "day", "10": "month", "9": "year"}
_SEP = "|"

# Q11424 film, Q33673 Kannada. P364 original language, P577 publication date, P291 place.
QUERY = """
SELECT ?film ?date ?precision ?place
  (SAMPLE(?en) AS ?title) (SAMPLE(?kn) AS ?titleKn)
  (GROUP_CONCAT(DISTINCT ?alt; separator="|") AS ?aliases)
  (GROUP_CONCAT(DISTINCT ?directorName; separator="|") AS ?directors)
  (GROUP_CONCAT(DISTINCT ?actorName; separator="|") AS ?cast)
WHERE {
  ?film wdt:P31 wd:Q11424; wdt:P364 wd:Q33673; p:P577 ?release.
  ?release psv:P577 [wikibase:timeValue ?date; wikibase:timePrecision ?precision].
  FILTER(?date >= "%(since)sT00:00:00Z"^^xsd:dateTime)
  OPTIONAL { ?release pq:P291 ?place. }
  OPTIONAL { ?film rdfs:label ?en FILTER(LANG(?en) = "en") }
  OPTIONAL { ?film rdfs:label ?kn FILTER(LANG(?kn) = "kn") }
  OPTIONAL { ?film skos:altLabel ?alt FILTER(LANG(?alt) IN ("en", "kn")) }
  OPTIONAL { ?film wdt:P57 [rdfs:label ?directorName] FILTER(LANG(?directorName) = "en") }
  OPTIONAL { ?film wdt:P161 [rdfs:label ?actorName] FILTER(LANG(?actorName) = "en") }
}
GROUP BY ?film ?date ?precision ?place
"""


class SourceError(Exception):
    """The source could not be read. Nothing in the catalogue changes."""


@dataclass
class SourceFilm:
    external_id: str
    title: str
    title_kn: str = ""
    aliases: list[str] = field(default_factory=list)
    directors: list[str] = field(default_factory=list)
    cast: list[str] = field(default_factory=list)
    release_date: date | None = None
    date_precision: str = "day"

    @property
    def url(self) -> str:
        return f"https://www.wikidata.org/wiki/{self.external_id}"

    def as_data(self) -> dict:
        return {**asdict(self), "release_date": str(self.release_date or "")}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(since: date) -> dict:
    query = QUERY % {"since": since.isoformat()}
    request = urllib.request.Request(  # noqa: S310 - constant https URL
        ENDPOINT,
        data=urllib.parse.urlencode({"query": query}).encode(),
        headers={
            "Accept": "application/sparql-results+json",
            "User-Agent": f"FilmShield/0.3 ({settings.WIKIDATA_CONTACT})",
        },
    )
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=90) as response:
            body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise SourceError("Response too large.")
        return json.loads(body)
    except (OSError, ValueError) as error:
        raise SourceError(f"Wikidata request failed: {error}") from error


def _clean(text: str) -> str:
    return "".join(c for c in text if c.isprintable() or c in "\u200c\u200d").strip()[:200]


def _names(text: str) -> list[str]:
    return sorted({name for part in text.split(_SEP) if (name := _clean(part))})[:50]


def parse(payload: dict) -> list[SourceFilm]:
    """One SourceFilm per film. Rows that do not make sense are dropped."""
    try:
        rows = payload["results"]["bindings"]
    except (KeyError, TypeError) as error:
        raise SourceError("Unexpected response shape.") from error

    films: dict[str, SourceFilm] = {}
    best: dict[str, tuple] = {}
    for row in rows:
        try:
            value = {key: str(cell["value"]) for key, cell in row.items()}
            external_id = value["film"].rsplit("/", 1)[-1]
            released = date.fromisoformat(value["date"][:10])
            precision = _PRECISION[value["precision"]]
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        title = _clean(value.get("title") or value.get("titleKn") or "")
        if not title or not _QID.fullmatch(external_id):
            continue
        # A full date beats a partial one, then an Indian release, then the earliest.
        in_india = value.get("place", "").endswith("/" + INDIA)
        rank = (precision != "day", not in_india, released)
        if external_id in best and best[external_id] <= rank:
            continue
        best[external_id] = rank
        films[external_id] = SourceFilm(
            external_id=external_id,
            title=title,
            title_kn=_clean(value.get("titleKn", "")),
            aliases=_names(value.get("aliases", "")),
            directors=_names(value.get("directors", "")),
            cast=_names(value.get("cast", "")),
            release_date=released,
            date_precision=precision,
        )
    return list(films.values())
