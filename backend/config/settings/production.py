"""Staging and production. Refuses to start when a required secret is missing."""

from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import DATABASES, MFA_ENCRYPTION_KEY, REDIS_URL, SECRET_KEY

if len(SECRET_KEY) < 50:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be at least 50 characters.")
if not DATABASES["default"]["PASSWORD"]:
    raise ImproperlyConfigured("POSTGRES_PASSWORD is required.")
if not REDIS_URL:
    # Without a shared cache, each web process would keep its own login rate limit.
    raise ImproperlyConfigured("REDIS_URL is required.")

try:
    Fernet(MFA_ENCRYPTION_KEY.encode())
except ValueError as error:
    raise ImproperlyConfigured("MFA_ENCRYPTION_KEY must be a Fernet key.") from error

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^api/v1/health/"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
