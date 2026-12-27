"""TOTP second factor. Secrets are encrypted at rest; recovery codes are stored hashed."""

import hashlib
import secrets
import time

import pyotp
from cryptography.fernet import Fernet
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare

from apps.accounts.models import TOTPDevice, User

STEP_SECONDS = 30
RECOVERY_CODE_COUNT = 10


class AlreadyEnrolledError(Exception):
    pass


def _now() -> float:
    return time.time()


def _cipher() -> Fernet:
    return Fernet(settings.MFA_ENCRYPTION_KEY.encode())


def _digest(code: str) -> str:
    # The codes carry 80 random bits, so a fast hash is enough.
    return hashlib.sha256(code.strip().lower().encode()).hexdigest()


def confirmed_device(user: User) -> TOTPDevice | None:
    return TOTPDevice.objects.filter(user=user, confirmed_at__isnull=False).first()


@transaction.atomic
def begin_setup(user: User) -> tuple[str, str]:
    """Returns (secret, otpauth URI) for an unconfirmed device, replacing any earlier try."""
    User.objects.select_for_update().get(pk=user.pk)
    if confirmed_device(user):
        raise AlreadyEnrolledError
    secret = pyotp.random_base32()
    TOTPDevice.objects.update_or_create(
        user=user,
        defaults={"secret_encrypted": _cipher().encrypt(secret.encode()).decode()},
    )
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="FilmShield")
    return secret, uri


def _accept_totp(device: TOTPDevice, code: str) -> bool:
    totp = pyotp.TOTP(_cipher().decrypt(device.secret_encrypted.encode()).decode())
    current = int(_now() // STEP_SECONDS)
    # One step of clock drift either way, and never the same step twice.
    for step in (current - 1, current, current + 1):
        expected = totp.at(step * STEP_SECONDS)
        if step > device.last_used_step and constant_time_compare(expected, code):
            device.last_used_step = step
            return True
    return False


@transaction.atomic
def confirm_setup(user: User, code: str) -> tuple[TOTPDevice, list[str]] | None:
    device = (
        TOTPDevice.objects.select_for_update().filter(user=user, confirmed_at__isnull=True).first()
    )
    if device is None or not _accept_totp(device, code):
        return None
    codes = [secrets.token_hex(10) for _ in range(RECOVERY_CODE_COUNT)]
    device.recovery_hashes = [_digest(c) for c in codes]
    device.confirmed_at = timezone.now()
    device.save()
    return device, codes


@transaction.atomic
def verify(user: User, *, code: str = "", recovery_code: str = "") -> TOTPDevice | None:
    device = (
        TOTPDevice.objects.select_for_update().filter(user=user, confirmed_at__isnull=False).first()
    )
    if device is None:
        return None
    if recovery_code:
        digest = _digest(recovery_code)
        if digest not in device.recovery_hashes:
            return None
        device.recovery_hashes = [h for h in device.recovery_hashes if h != digest]
    elif not _accept_totp(device, code):
        return None
    device.save()
    return device


def remove_device(user: User) -> None:
    """Forces re-enrolment. Sessions tied to the old device stop working."""
    TOTPDevice.objects.filter(user=user).delete()
