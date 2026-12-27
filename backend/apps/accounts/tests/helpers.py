import itertools

import pyotp
from rest_framework.test import APIClient

from apps.accounts.models import MFA_ROLES, User

PASSWORD = "correct-horse-battery-staple"
_emails = itertools.count()


def make(role, email=None):
    email = email or f"{role}{next(_emails)}@example.com"
    return User.objects.create_user(email, PASSWORD, role=role)


def post(client, url, data=None, method="post"):
    token = client.cookies["csrftoken"].value
    return getattr(client, method)(url, data or {}, format="json", HTTP_X_CSRFTOKEN=token)


def new_client():
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/v1/auth/csrf")
    return client


def password_step(client, user, password=PASSWORD):
    return post(client, "/api/v1/auth/login", {"email": user.email, "password": password})


def enrol(client):
    """Runs setup and confirm for a client that has passed the password step."""
    secret = post(client, "/api/v1/auth/mfa/setup").json()["secret"]
    response = post(client, "/api/v1/auth/mfa/confirm", {"code": pyotp.TOTP(secret).now()})
    assert response.status_code == 200, response.content
    return secret, response.json()["recovery_codes"]


def client_for(user):
    """A client fully logged in, through the second factor when the role needs it."""
    client = new_client()
    assert password_step(client, user).status_code == 200
    if user.role in MFA_ROLES:
        enrol(client)
    return client
