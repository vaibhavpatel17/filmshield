import hashlib

from rest_framework.throttling import SimpleRateThrottle


class LoginIPThrottle(SimpleRateThrottle):
    scope = "login_ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginAccountThrottle(SimpleRateThrottle):
    """Limits guesses against one account even when they come from many addresses."""

    scope = "login_account"

    def get_cache_key(self, request, view):
        email = request.data.get("email") if isinstance(request.data, dict) else None
        if not isinstance(email, str):
            return None
        ident = hashlib.sha256(email.strip().lower().encode()).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": ident}


class MFAThrottle(SimpleRateThrottle):
    """Six digits are guessable without a limit."""

    scope = "mfa"

    def get_cache_key(self, request, view):
        pending = request.session.get("pending_mfa")
        ident = pending["user"] if pending else self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
