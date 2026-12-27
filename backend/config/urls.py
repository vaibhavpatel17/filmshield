from django.urls import include, path

from apps.common import health

api = [
    path("health/live", health.live),
    path("health/ready", health.ready),
    path("", include("apps.accounts.urls")),
    path("", include("apps.audit.urls")),
    path("", include("apps.catalogue.urls")),
]

urlpatterns = [path("api/v1/", include(api))]
