"""Developer machine and local Compose. Plain HTTP, never for real data."""

import base64

from .base import *  # noqa: F403
from .base import MFA_ENCRYPTION_KEY, SECRET_KEY, env_bool

DEBUG = env_bool("DJANGO_DEBUG")
SECRET_KEY = SECRET_KEY or "local-only-insecure-key-do-not-use-anywhere-else"
_DEV_KEY = base64.urlsafe_b64encode(b"local-only-insecure".ljust(32, b"!")).decode()
MFA_ENCRYPTION_KEY = MFA_ENCRYPTION_KEY or _DEV_KEY
