from rest_framework import authentication

from apps.accounts.mfa import confirmed_device
from apps.accounts.models import MFA_ROLES


class SessionAuthentication(authentication.SessionAuthentication):
    """Session login that also insists on the second factor.

    The check lives here, not in a permission class, so no view can forget it.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user = result[0]
        if user.role in MFA_ROLES:
            device = confirmed_device(user)
            if device is None or request.session.get("mfa_device") != device.pk:
                return None
        return result

    def authenticate_header(self, request):
        return "Session"
