from django.db.models import Q
from rest_framework import exceptions, generics
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated

from apps.accounts.permissions import IsInvestigator
from apps.audit.services import client_ip, record
from apps.catalogue.models import Film, ReleaseStatus
from apps.catalogue.serializers import FilmSerializer


class _FilmView:
    """Everyone signed in may read. Investigators and Super Admins may write."""

    serializer_class = FilmSerializer
    queryset = Film.objects.prefetch_related("sources")

    def get_permissions(self):
        cls = IsAuthenticated if self.request.method in SAFE_METHODS else IsInvestigator
        return [cls()]

    def _save(self, serializer, action: str):
        film = serializer.save()
        record(
            action,
            actor=self.request.user,
            ip=client_ip(self.request),
            target=film,
            metadata={"fields": sorted(serializer.validated_data)},
        )


class FilmListView(_FilmView, generics.ListCreateAPIView):
    def get_queryset(self):
        films = super().get_queryset()
        if status := self.request.query_params.get("status"):
            if status not in ReleaseStatus.values:
                raise exceptions.ValidationError({"status": "Unknown status."})
            films = films.with_status(status)
        if text := self.request.query_params.get("q", "")[:100]:
            films = films.filter(Q(title__icontains=text) | Q(title_kn__icontains=text))
        return films

    def perform_create(self, serializer):
        self._save(serializer, "film.added")


class FilmDetailView(_FilmView, generics.RetrieveUpdateAPIView):
    http_method_names = ["get", "patch", "head", "options"]

    def perform_update(self, serializer):
        self._save(serializer, "film.changed")
