import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from apps.accounts.models import Role
from apps.accounts.tests.helpers import client_for, make, post
from apps.audit.models import AuditLog
from apps.catalogue import services, tasks, wikidata
from apps.catalogue.models import Film, ReleaseStatus, SourceRecord, today

pytestmark = pytest.mark.django_db
SAMPLE = Path(__file__).parent / "sample_wikidata.json"


def sample():
    return wikidata.parse(json.loads(SAMPLE.read_text("utf-8")))


def one(**changes):
    values = {"external_id": "Q1", "title": "Example", "release_date": date(2026, 12, 18)}
    return wikidata.SourceFilm(**{**values, **changes})


def test_parse_prefers_the_indian_date_and_drops_untitled_films():
    films = {f.external_id: f for f in sample()}
    assert set(films) == {"Q900000001", "Q900000002"}
    first = films["Q900000001"]
    assert first.release_date == date(2026, 12, 18)
    assert first.aliases == ["SF One", "Sample 1"]
    assert first.cast == ["Divya S", "Kiran B"]
    assert films["Q900000002"].date_precision == "year"


def test_parse_drops_bad_rows_and_rejects_bad_shapes():
    bad = {"film": {"value": "http://x/javascript:alert"}, "date": {"value": "soon"}}
    assert wikidata.parse({"results": {"bindings": [bad, {}, {"film": None}]}}) == []
    with pytest.raises(wikidata.SourceError):
        wikidata.parse({"error": "nope"})


def test_import_twice_creates_no_duplicates_and_keeps_provenance():
    assert services.import_films(sample())["created"] == 2
    assert services.import_films(sample())["unchanged"] == 2
    assert Film.objects.count() == 2
    record = SourceRecord.objects.get(external_id="Q900000001")
    assert record.url == "https://www.wikidata.org/wiki/Q900000001"
    assert record.data["release_date"] == "2026-12-18"
    assert AuditLog.objects.filter(action="catalogue.imported").count() == 1


def test_source_changes_update_but_blanks_do_not_erase():
    services.import_films([one(directors=["A"])])
    services.import_films([one(release_date=date(2026, 12, 25))])
    film = Film.objects.get()
    assert (film.release_date, film.directors) == (date(2026, 12, 25), ["A"])


def test_a_date_set_by_a_person_survives_imports():
    services.import_films([one()])
    Film.objects.update(release_date=date(2027, 1, 1), date_locked=True)
    services.import_films([one(release_date=date(2026, 12, 25))])
    assert Film.objects.get().release_date == date(2027, 1, 1)


def test_manual_entry_is_joined_only_when_title_and_year_match():
    Film.objects.create(title="example", release_date=date(2026, 12, 1))
    services.import_films([one()])
    assert Film.objects.count() == 1
    services.import_films([one(external_id="Q2", release_date=date(2010, 5, 5))])
    assert Film.objects.count() == 2  # an older film with the same name is another film


@pytest.mark.parametrize(
    "offset,expected",
    [
        (1, ReleaseStatus.UPCOMING),
        (0, ReleaseStatus.RELEASE_WEEK),
        (-6, ReleaseStatus.RELEASE_WEEK),
        (-7, ReleaseStatus.RELEASED),
        (None, ReleaseStatus.UNKNOWN),
    ],
)
def test_release_status_matches_in_python_and_database(offset, expected):
    released = None if offset is None else today() + timedelta(days=offset)
    film = Film.objects.create(title="T", release_date=released)
    assert film.release_status == expected
    for status in ReleaseStatus.values:
        assert Film.objects.with_status(status).exists() == (status == expected)


def test_a_year_only_date_is_never_in_release_week():
    film = Film.objects.create(title="T", release_date=today(), date_precision="year")
    assert film.release_status == ReleaseStatus.UNKNOWN
    assert not Film.objects.with_status(ReleaseStatus.RELEASE_WEEK).exists()


def test_task_imports_what_the_source_returns(monkeypatch):
    monkeypatch.setattr(wikidata, "fetch", lambda since: json.loads(SAMPLE.read_text("utf-8")))
    assert tasks.import_films()["created"] == 2


def test_source_failure_changes_nothing(monkeypatch):
    services.import_films([one()])

    def fail(*args, **kwargs):
        raise wikidata.SourceError("down")

    monkeypatch.setattr(wikidata, "fetch", fail)
    with pytest.raises(CommandError):
        call_command("import_films")
    assert Film.objects.count() == 1


def test_command_lists_recent_releases(capsys):
    call_command("import_films", file=SAMPLE, list_days=10000)
    assert "Sample Film One" in capsys.readouterr().out


def test_investigator_adds_and_corrects_a_film():
    client = client_for(make(Role.INVESTIGATOR))
    day = str(today())
    response = post(client, "/api/v1/films", {"title": "Manual", "release_date": day})
    assert response.status_code == 201, response.content
    body = response.json()
    assert (body["release_status"], body["date_locked"]) == ("release_week", True)

    later = str(today() + timedelta(days=3))
    url = f"/api/v1/films/{body['id']}"
    changed = post(client, url, {"release_date": later}, method="patch").json()
    assert changed["release_status"] == "upcoming"  # the window moved with the date
    assert AuditLog.objects.filter(action__startswith="film.").count() == 2


def test_list_filters_by_status_and_title():
    Film.objects.create(title="Now Showing", release_date=today())
    Film.objects.create(title="Old One", release_date=today() - timedelta(days=60))
    client = client_for(make(Role.VIEWER))

    def titles(query):
        return [f["title"] for f in client.get("/api/v1/films" + query).json()["results"]]

    assert titles("?status=release_week") == ["Now Showing"]
    assert titles("?q=old") == ["Old One"]
    assert client.get("/api/v1/films?status=x").status_code == 400
