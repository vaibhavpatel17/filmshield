from rest_framework.permissions import BasePermission

from apps.accounts.models import Role


class IsSuperAdmin(BasePermission):
    def has_permission(self, request, view) -> bool:
        return request.user.is_authenticated and request.user.role == Role.SUPER_ADMIN


class IsInvestigator(BasePermission):
    """Investigators, and Super Admins who can do anything they can."""

    def has_permission(self, request, view) -> bool:
        return request.user.is_authenticated and request.user.role in {
            Role.SUPER_ADMIN,
            Role.INVESTIGATOR,
        }
