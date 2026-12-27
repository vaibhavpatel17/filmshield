import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower
from django.utils.crypto import salted_hmac


class Role(models.TextChoices):
    SUPER_ADMIN = "super_admin", "Super Admin"
    INVESTIGATOR = "investigator", "Investigator"
    VIEWER = "viewer", "Analyst / Viewer"


# Roles that cannot use the system without a second factor.
MFA_ROLES = frozenset({Role.SUPER_ADMIN, Role.INVESTIGATOR})


class UserManager(BaseUserManager):
    def create_user(self, email: str, password: str, role: str = Role.VIEWER, **extra):
        if not email:
            raise ValueError("Email is required.")
        user = self.model(email=email.strip().lower(), role=role, **extra)
        user.set_password(password)
        user.full_clean(exclude=["password"])
        user.save(using=self._db)
        return user

    def get_by_natural_key(self, email: str):
        return self.get(email__iexact=email.strip())


class User(AbstractBaseUser):
    """Internal team member. Accounts are deactivated, never deleted, to keep history."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=120, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.VIEWER)
    is_active = models.BooleanField(default=True)
    # Raised on deactivation so that old sessions stay dead after reactivation.
    session_version = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
            models.CheckConstraint(
                condition=models.Q(role__in=Role.values), name="accounts_user_role_valid"
            ),
        ]

    def __str__(self) -> str:
        return self.email

    def _get_session_auth_hash(self, secret=None):
        # Django compares this on every request; it covers password and session_version.
        return salted_hmac(
            "apps.accounts.User.session",
            f"{self.password}:{self.session_version}",
            secret=secret,
            algorithm="sha256",
        ).hexdigest()


class TOTPDevice(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="totp_device")
    secret_encrypted = models.TextField()
    confirmed_at = models.DateTimeField(null=True)
    last_used_step = models.BigIntegerField(default=0)
    recovery_hashes = models.JSONField(default=list)
