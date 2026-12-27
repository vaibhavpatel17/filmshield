from django.contrib.auth import authenticate, logout
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import exceptions, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import mfa, services, sessions
from apps.accounts.models import MFA_ROLES, User
from apps.accounts.permissions import IsSuperAdmin
from apps.accounts.serializers import (
    CreateUserSerializer,
    LoginSerializer,
    MFAConfirmSerializer,
    MFAVerifySerializer,
    UpdateUserSerializer,
    UserSerializer,
)
from apps.accounts.throttles import LoginAccountThrottle, LoginIPThrottle, MFAThrottle
from apps.audit.services import client_ip, record
from apps.common.pagination import CursorPagination


@method_decorator(ensure_csrf_cookie, name="get")
class CsrfView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)


# DRF only checks CSRF for logged-in users, so login must ask for it explicitly.
@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginIPThrottle, LoginAccountThrottle]

    def post(self, request):
        data = LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        email = data.validated_data["email"].lower()
        user = authenticate(request, username=email, password=data.validated_data["password"])
        if user is None:
            record("auth.login_failed", ip=client_ip(request), metadata={"email": email})
            raise exceptions.AuthenticationFailed("Invalid email or password.")
        if user.role in MFA_ROLES:
            sessions.start_pending(request, user)
            enrolled = mfa.confirmed_device(user) is not None
            return Response({"mfa_required": True, "enrolled": enrolled})
        sessions.finish_login(request, user)
        record("auth.login", actor=user, ip=client_ip(request))
        return Response(UserSerializer(user).data)


def _require_pending(request) -> User:
    user = sessions.pending_user(request)
    if user is None:
        raise exceptions.AuthenticationFailed("Log in with your password first.")
    return user


@method_decorator(csrf_protect, name="dispatch")
class MFASetupView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [MFAThrottle]

    def post(self, request):
        user = _require_pending(request)
        try:
            secret, uri = mfa.begin_setup(user)
        except mfa.AlreadyEnrolledError as error:
            raise exceptions.ValidationError({"detail": "MFA is already set up."}) from error
        return Response({"secret": secret, "otpauth_uri": uri})


@method_decorator(csrf_protect, name="dispatch")
class MFAConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [MFAThrottle]

    def post(self, request):
        user = _require_pending(request)
        data = MFAConfirmSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        result = mfa.confirm_setup(user, data.validated_data["code"])
        if result is None:
            record("auth.mfa_failed", actor=user, ip=client_ip(request))
            raise exceptions.AuthenticationFailed("Invalid code.")
        device, codes = result
        sessions.finish_login(request, user, device)
        record("auth.mfa_enrolled", actor=user, ip=client_ip(request))
        record("auth.login", actor=user, ip=client_ip(request))
        return Response({"user": UserSerializer(user).data, "recovery_codes": codes})


@method_decorator(csrf_protect, name="dispatch")
class MFAVerifyView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [MFAThrottle]

    def post(self, request):
        user = _require_pending(request)
        data = MFAVerifySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        device = mfa.verify(user, **data.validated_data)
        if device is None:
            record("auth.mfa_failed", actor=user, ip=client_ip(request))
            raise exceptions.AuthenticationFailed("Invalid code.")
        sessions.finish_login(request, user, device)
        used = "recovery_code" if data.validated_data.get("recovery_code") else "totp"
        record("auth.login", actor=user, ip=client_ip(request), metadata={"factor": used})
        return Response(UserSerializer(user).data)


class UserMFAResetView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, user_id):
        user = get_object_or_404(User, pk=user_id)
        if user.pk == request.user.pk:
            raise exceptions.ValidationError(
                {"detail": "Ask another Super Admin, or use the reset_mfa command."}
            )
        services.reset_mfa(actor=request.user, ip=client_ip(request), user=user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class LogoutView(APIView):
    def post(self, request):
        record("auth.logout", actor=request.user, ip=client_ip(request))
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class UserListView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        paginator = CursorPagination()
        paginator.ordering = "-created_at"
        page = paginator.paginate_queryset(User.objects.all(), request, view=self)
        return paginator.get_paginated_response(UserSerializer(page, many=True).data)

    def post(self, request):
        data = CreateUserSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = services.create_user(
            actor=request.user, ip=client_ip(request), **data.validated_data
        )
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class UserDetailView(APIView):
    permission_classes = [IsSuperAdmin]

    def patch(self, request, user_id):
        get_object_or_404(User, pk=user_id)
        data = UpdateUserSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            user = services.update_user(
                actor=request.user,
                ip=client_ip(request),
                user_id=user_id,
                changes=data.validated_data,
            )
        except services.LastAdminError as error:
            raise exceptions.ValidationError({"detail": str(error)}) from error
        return Response(UserSerializer(user).data)
