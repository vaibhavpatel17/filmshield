"""Login state: pending second factor, idle and absolute expiry."""

import time

from django.conf import settings
from django.contrib.auth import login, logout

from apps.accounts.models import User

BACKEND = "django.contrib.auth.backends.ModelBackend"


def _now() -> float:
    return time.time()


def start_pending(request, user: User) -> None:
    """Password accepted, second factor still owed. The user is NOT logged in."""
    request.session.flush()
    request.session["pending_mfa"] = {
        "user": str(user.pk),
        "at": _now(),
        "auth_hash": user.get_session_auth_hash(),
    }


def pending_user(request) -> User | None:
    pending = request.session.get("pending_mfa")
    if not pending or _now() - pending["at"] > settings.MFA_PENDING_SECONDS:
        return None
    user = User.objects.filter(pk=pending["user"], is_active=True).first()
    # A password change or deactivation since the first step cancels it.
    if user is None or user.get_session_auth_hash() != pending["auth_hash"]:
        return None
    return user


def finish_login(request, user: User, device=None) -> None:
    request.session.pop("pending_mfa", None)
    login(request, user, backend=BACKEND)
    request.session["login_at"] = request.session["last_seen"] = _now()
    if device is not None:
        request.session["mfa_device"] = device.pk


class SessionExpiryMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            now = _now()
            started = request.session.get("login_at", 0)
            seen = request.session.get("last_seen", 0)
            if (
                now - started > settings.SESSION_COOKIE_AGE
                or now - seen > settings.SESSION_IDLE_SECONDS
            ):
                logout(request)
            elif now - seen > 60:  # avoid a database write on every request
                request.session["last_seen"] = now
        return self.get_response(request)
