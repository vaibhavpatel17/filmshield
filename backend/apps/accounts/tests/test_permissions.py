"""Every endpoint against every role. A new URL fails this test until it is listed here."""

import pytest
from django.urls import URLPattern, get_resolver

from apps.accounts.models import Role
from apps.accounts.tests.helpers import client_for, make, new_client, post

pytestmark = pytest.mark.django_db

PUBLIC = None
EVERYONE = {Role.SUPER_ADMIN, Role.INVESTIGATOR, Role.VIEWER}
ADMIN = {Role.SUPER_ADMIN}
STAFF = {Role.SUPER_ADMIN, Role.INVESTIGATOR}

MATRIX = {
    ("get", "api/v1/health/live"): PUBLIC,
    ("get", "api/v1/health/ready"): PUBLIC,
    ("get", "api/v1/auth/csrf"): PUBLIC,
    ("post", "api/v1/auth/login"): PUBLIC,
    ("post", "api/v1/auth/mfa/setup"): PUBLIC,  # each needs a pending password login
    ("post", "api/v1/auth/mfa/confirm"): PUBLIC,
    ("post", "api/v1/auth/mfa/verify"): PUBLIC,
    ("post", "api/v1/auth/logout"): EVERYONE,
    ("get", "api/v1/auth/me"): EVERYONE,
    ("get", "api/v1/users"): ADMIN,
    ("post", "api/v1/users"): ADMIN,
    ("patch", "api/v1/users/<uuid:user_id>"): ADMIN,
    ("post", "api/v1/users/<uuid:user_id>/mfa/reset"): ADMIN,
    ("get", "api/v1/audit-logs"): ADMIN,
    ("get", "api/v1/films"): EVERYONE,
    ("post", "api/v1/films"): STAFF,
    ("get", "api/v1/films/<int:film_id>"): EVERYONE,
    ("patch", "api/v1/films/<int:film_id>"): STAFF,
}


def routes(patterns=None, prefix=""):
    for item in patterns or get_resolver().url_patterns:
        path = prefix + str(item.pattern)
        if isinstance(item, URLPattern):
            yield path, item.callback
        else:
            yield from routes(item.url_patterns, path)


def test_matrix_covers_every_endpoint():
    found = set()
    for path, view in routes():
        cls = getattr(view, "view_class", None)
        if cls is None:  # the two plain health functions
            found.add(("get", path))
            continue
        methods = ("get", "post", "put", "patch", "delete")
        found |= {(m, path) for m in methods if hasattr(cls, m) and m in cls.http_method_names}
    assert found == set(MATRIX)


PROTECTED = [(m, p, roles) for (m, p), roles in MATRIX.items() if roles is not PUBLIC]


def call(client, method, path, target):
    url = "/" + path.replace("<uuid:user_id>", str(target.pk)).replace("<int:film_id>", "1")
    return client.get(url) if method == "get" else post(client, url, method=method)


@pytest.mark.parametrize("method,path,roles", PROTECTED)
def test_anonymous_is_refused(method, path, roles):
    assert call(new_client(), method, path, make(Role.VIEWER)).status_code == 401


@pytest.mark.parametrize("role", sorted(EVERYONE))
@pytest.mark.parametrize("method,path,roles", PROTECTED)
def test_role_access(method, path, roles, role):
    response = call(client_for(make(role)), method, path, make(Role.VIEWER))
    if role in roles:
        assert response.status_code not in (401, 403)
    else:
        assert response.status_code == 403
