from rest_framework.permissions import BasePermission

from apps.accounts.models import Role


class IsSuperAdmin(BasePermission):
    def has_permission(self, request, view) -> bool:
        return request.user.is_authenticated and request.user.role == Role.SUPER_ADMIN
