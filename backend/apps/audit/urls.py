from django.urls import path

from apps.audit import views

urlpatterns = [path("audit-logs", views.AuditLogListView.as_view())]
