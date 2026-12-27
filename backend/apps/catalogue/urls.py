from django.urls import path

from apps.catalogue import views

urlpatterns = [
    path("films", views.FilmListView.as_view()),
    path("films/<int:film_id>", views.FilmDetailView.as_view(lookup_url_kwarg="film_id")),
]
