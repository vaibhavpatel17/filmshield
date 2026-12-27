from django.urls import path

from apps.accounts import views

urlpatterns = [
    path("auth/csrf", views.CsrfView.as_view()),
    path("auth/login", views.LoginView.as_view()),
    path("auth/mfa/setup", views.MFASetupView.as_view()),
    path("auth/mfa/confirm", views.MFAConfirmView.as_view()),
    path("auth/mfa/verify", views.MFAVerifyView.as_view()),
    path("auth/logout", views.LogoutView.as_view()),
    path("auth/me", views.MeView.as_view()),
    path("users", views.UserListView.as_view()),
    path("users/<uuid:user_id>", views.UserDetailView.as_view()),
    path("users/<uuid:user_id>/mfa/reset", views.UserMFAResetView.as_view()),
]
