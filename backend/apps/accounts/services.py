"""All account changes go through here so each one is audited."""

from django.db import transaction

from apps.accounts.mfa import remove_device
from apps.accounts.models import Role, User
from apps.audit.services import record


class LastAdminError(Exception):
    pass


@transaction.atomic
def create_user(*, actor, ip, email: str, password: str, role: str, full_name: str = "") -> User:
    user = User.objects.create_user(email, password, role=role, full_name=full_name)
    record("user.created", actor=actor, ip=ip, target=user, metadata={"role": role})
    return user


@transaction.atomic
def update_user(*, actor, ip, user_id, changes: dict) -> User:
    # Lock the admins so two requests cannot demote each other and leave none.
    admins = list(
        User.objects.select_for_update()
        .filter(role=Role.SUPER_ADMIN, is_active=True)
        .values_list("pk", flat=True)
    )
    user = User.objects.select_for_update().get(pk=user_id)
    loses_admin = user.pk in admins and (
        changes.get("role", user.role) != Role.SUPER_ADMIN
        or not changes.get("is_active", user.is_active)
    )
    if loses_admin and len(admins) == 1:
        raise LastAdminError("At least one active Super Admin is required.")

    deactivating = user.is_active and changes.get("is_active") is False
    before = {name: getattr(user, name) for name in changes}
    for name, value in changes.items():
        setattr(user, name, value)
    fields = list(changes)
    if deactivating:
        user.session_version += 1
        fields.append("session_version")
    user.save(update_fields=fields)
    diff = {k: {"from": before[k], "to": v} for k, v in changes.items() if before[k] != v}
    if diff:
        record("user.updated", actor=actor, ip=ip, target=user, metadata=diff)
    return user


@transaction.atomic
def reset_mfa(*, actor, ip, user: User) -> None:
    remove_device(user)
    record("auth.mfa_reset", actor=actor, ip=ip, target=user)
