import time

import pyotp
import pytest
from django.core.management import call_command

from apps.accounts import mfa, sessions
from apps.accounts.models import MFA_ROLES, Role, TOTPDevice
from apps.accounts.tests.helpers import (
    client_for,
    enrol,
    make,
    new_client,
    password_step,
    post,
)
from apps.audit.models import AuditLog

pytestmark = pytest.mark.django_db

ME = "/api/v1/auth/me"
VERIFY = "/api/v1/auth/mfa/verify"


@pytest.fixture
def clock(monkeypatch):
    """Moves time forward for both the TOTP steps and the session limits."""
    state = {"now": time.time()}
    monkeypatch.setattr(mfa, "_now", lambda: state["now"])
    monkeypatch.setattr(sessions, "_now", lambda: state["now"])

    def advance(seconds):
        state["now"] += seconds

    advance.now = lambda: state["now"]
    return advance


def enrolled_user(role=Role.INVESTIGATOR):
    user = make(role)
    client = new_client()
    password_step(client, user)
    secret, codes = enrol(client)
    return user, secret, codes


@pytest.mark.parametrize("role", sorted(MFA_ROLES))
def test_password_alone_is_not_enough(role):
    user = make(role)
    client = new_client()
    assert password_step(client, user).json() == {"mfa_required": True, "enrolled": False}
    assert client.get(ME).status_code == 401
    enrol(client)
    assert client.get(ME).status_code == 200


def test_viewer_needs_no_second_factor():
    assert client_for(make(Role.VIEWER)).get(ME).status_code == 200


def test_secret_and_recovery_codes_are_not_stored_in_clear():
    _, secret, codes = enrolled_user()
    device = TOTPDevice.objects.get()
    assert secret not in device.secret_encrypted
    assert not set(codes) & set(device.recovery_hashes)


def test_enrolled_user_cannot_replace_the_device_with_just_a_password():
    user, _, _ = enrolled_user()
    client = new_client()
    password_step(client, user)
    assert post(client, "/api/v1/auth/mfa/setup").status_code == 400


def test_totp_login_and_replay_protection(clock):
    user, secret, _ = enrolled_user()
    clock(90)
    code = pyotp.TOTP(secret).at(clock.now())
    first = new_client()
    password_step(first, user)
    assert post(first, VERIFY, {"code": code}).status_code == 200
    assert first.get(ME).status_code == 200
    second = new_client()
    password_step(second, user)
    assert post(second, VERIFY, {"code": code}).status_code == 401


def test_recovery_code_works_once():
    user, _, codes = enrolled_user()
    for expected in (200, 401):
        client = new_client()
        password_step(client, user)
        assert post(client, VERIFY, {"recovery_code": codes[0]}).status_code == expected


def test_code_guessing_is_rate_limited(clock):
    user, secret, _ = enrolled_user()
    client = new_client()
    password_step(client, user)
    wrong = "000000" if pyotp.TOTP(secret).at(clock.now()) != "000000" else "111111"
    codes = [post(client, VERIFY, {"code": wrong}).status_code for _ in range(12)]
    assert 429 in codes
    assert AuditLog.objects.filter(action="auth.mfa_failed").exists()


@pytest.mark.parametrize("url", [VERIFY, "/api/v1/auth/mfa/setup", "/api/v1/auth/mfa/confirm"])
def test_mfa_endpoints_need_csrf_and_a_password_step(url):
    client = new_client()
    assert client.post(url, {}, format="json").status_code == 403
    assert post(client, url, {"code": "123456"}).status_code == 401


def test_pending_login_expires(clock):
    user, secret, _ = enrolled_user()
    client = new_client()
    password_step(client, user)
    clock(301)
    code = pyotp.TOTP(secret).at(clock.now())
    assert post(client, VERIFY, {"code": code}).status_code == 401


def test_idle_session_expires(clock):
    client = client_for(make(Role.VIEWER))
    clock(29 * 60)
    assert client.get(ME).status_code == 200
    clock(31 * 60)
    assert client.get(ME).status_code == 401


def test_active_session_still_ends_after_the_absolute_limit(clock):
    client = client_for(make(Role.VIEWER))
    for _ in range(23):  # 7 h 40 min of steady use
        clock(20 * 60)
        assert client.get(ME).status_code == 200
    clock(21 * 60)
    assert client.get(ME).status_code == 401


def test_deactivation_kills_sessions_even_after_reactivation():
    admin = client_for(make(Role.SUPER_ADMIN))
    user = make(Role.VIEWER)
    client = client_for(user)
    url = f"/api/v1/users/{user.pk}"
    post(admin, url, {"is_active": False}, method="patch")
    assert client.get(ME).status_code == 401
    assert password_step(new_client(), user).status_code == 401
    post(admin, url, {"is_active": True}, method="patch")
    assert client.get(ME).status_code == 401


def test_deactivation_cancels_a_half_finished_login(clock):
    user, secret, _ = enrolled_user()
    client = new_client()
    password_step(client, user)
    type(user).objects.filter(pk=user.pk).update(is_active=False)
    clock(90)
    code = pyotp.TOTP(secret).at(clock.now())
    assert post(client, VERIFY, {"code": code}).status_code == 401


def test_password_change_ends_sessions():
    user = make(Role.VIEWER)
    client = client_for(user)
    user.set_password("another-long-passphrase-77")
    user.save()
    assert client.get(ME).status_code == 401


def test_promotion_forces_a_new_login_with_mfa():
    user = make(Role.VIEWER)
    client = client_for(user)
    type(user).objects.filter(pk=user.pk).update(role=Role.INVESTIGATOR)
    assert client.get(ME).status_code == 401


def test_admin_reset_ends_sessions_and_allows_enrolment_again():
    admin = client_for(make(Role.SUPER_ADMIN))
    user = make(Role.INVESTIGATOR)
    client = client_for(user)
    assert post(admin, f"/api/v1/users/{user.pk}/mfa/reset").status_code == 204
    assert client.get(ME).status_code == 401
    again = new_client()
    assert password_step(again, user).json()["enrolled"] is False
    assert AuditLog.objects.filter(action="auth.mfa_reset").count() == 1


def test_reset_command():
    user, _, _ = enrolled_user(Role.SUPER_ADMIN)
    call_command("reset_mfa", user.email)
    assert not TOTPDevice.objects.exists()
