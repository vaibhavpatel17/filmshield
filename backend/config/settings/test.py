import base64
import os

from .base import *  # noqa: F403

SECRET_KEY = "test-only-key-with-enough-length-to-satisfy-django-checks-0123456789"  # noqa: S105
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
MFA_ENCRYPTION_KEY = base64.urlsafe_b64encode(os.urandom(32)).decode()
