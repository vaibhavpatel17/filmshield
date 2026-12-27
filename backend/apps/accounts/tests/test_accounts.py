import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.accounts.tests.helpers import PASSWORD, client_for, make, new_client, post
from apps.audit.models import AuditLog

pytestmark = pytest.mark.django_db


def test_login_me_logout():
    client = client_for(make(Role.VIEWER))
    assert client.get("/api/v1/auth/me").json()["role"] == Role.VIEWER
    assert post(client, "/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401


def test_login_without_csrf_token_is_rejected():
    make(Role.VIEWER, "viewer@example.com")
    client = APIClient(enforce_csrf_checks=True)
    body = {"email": "viewer@example.com", "password": PASSWORD}
    assert client.post("/api/v1/auth/login", body, format="json").status_code == 403


def test_logged_in_write_without_csrf_token_is_rejected():
    client = client_for(make(Role.SUPER_ADMIN))
    assert client.post("/api/v1/users", {}, format="json").status_code == 403


@pytest.mark.parametrize("email", ["viewer@example.com", "nobody@example.com"])
def test_bad_login_gives_same_answer_and_is_audited(email):
    make(Role.VIEWER, "viewer@example.com")
    response = post(new_client(), "/api/v1/auth/login", {"email": email, "password": "wrong"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password."
    assert AuditLog.objects.filter(action="auth.login_failed").count() == 1


def test_login_is_rate_limited_per_account():
    make(Role.VIEWER, "viewer@example.com")
    client = new_client()
    body = {"email": "viewer@example.com", "password": "wrong"}
    codes = [post(client, "/api/v1/auth/login", body).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]


def test_deactivated_user_loses_existing_session():
    user = make(Role.INVESTIGATOR)
    client = client_for(user)
    User.objects.filter(pk=user.pk).update(is_active=False)
    assert client.get("/api/v1/auth/me").status_code == 401


@pytest.mark.parametrize("role", [Role.INVESTIGATOR, Role.VIEWER])
@pytest.mark.parametrize("url", ["/api/v1/users", "/api/v1/audit-logs"])
def test_only_super_admin_sees_admin_endpoints(role, url):
    assert client_for(make(role)).get(url).status_code == 403


@pytest.mark.parametrize("url", ["/api/v1/users", "/api/v1/audit-logs", "/api/v1/auth/me"])
def test_anonymous_is_refused(url):
    assert APIClient().get(url).status_code == 401


@pytest.mark.parametrize("role", [Role.INVESTIGATOR, Role.VIEWER])
def test_non_admin_cannot_raise_own_role(role):
    user = make(role)
    client = client_for(user)
    url = f"/api/v1/users/{user.pk}"
    response = post(client, url, {"role": Role.SUPER_ADMIN}, method="patch")
    assert response.status_code == 403
    user.refresh_from_db()
    assert user.role == role


def test_super_admin_creates_user_without_leaking_password():
    client = client_for(make(Role.SUPER_ADMIN))
    body = {"email": "New@Example.com", "role": Role.INVESTIGATOR, "password": PASSWORD}
    response = post(client, "/api/v1/users", body)
    assert response.status_code == 201
    assert "password" not in response.json()
    assert User.objects.get(email="new@example.com").password.startswith("argon2")
    assert PASSWORD not in str(list(AuditLog.objects.values()))
    assert post(client, "/api/v1/users", body).status_code == 400


def test_weak_password_is_refused():
    client = client_for(make(Role.SUPER_ADMIN))
    body = {"email": "a@example.com", "role": Role.VIEWER, "password": "short"}
    assert post(client, "/api/v1/users", body).status_code == 400


def test_last_super_admin_cannot_be_removed():
    admin = make(Role.SUPER_ADMIN)
    client = client_for(admin)
    url = f"/api/v1/users/{admin.pk}"
    for change in ({"role": Role.VIEWER}, {"is_active": False}):
        assert post(client, url, change, method="patch").status_code == 400


def test_create_super_admin_command(monkeypatch):
    monkeypatch.setenv("SUPER_ADMIN_PASSWORD", PASSWORD)
    call_command("create_super_admin", "boss@example.com")
    assert User.objects.get(email="boss@example.com").role == Role.SUPER_ADMIN


def test_health():
    assert APIClient().get("/api/v1/health/live").status_code == 200
    assert APIClient().get("/api/v1/health/ready").status_code == 200
