from rest_framework import serializers

from apps.catalogue.models import Film, Precision


class FilmSerializer(serializers.ModelSerializer):
    release_status = serializers.CharField(read_only=True)
    aliases = serializers.ListField(
        child=serializers.CharField(max_length=200), max_length=50, required=False
    )
    directors = serializers.ListField(
        child=serializers.CharField(max_length=200), max_length=50, required=False
    )
    cast = serializers.ListField(
        child=serializers.CharField(max_length=200), max_length=50, required=False
    )
    sources = serializers.SerializerMethodField()

    class Meta:
        model = Film
        fields = [
            "id",
            "title",
            "title_kn",
            "aliases",
            "directors",
            "cast",
            "release_date",
            "date_precision",
            "date_locked",
            "release_status",
            "sources",
            "updated_at",
        ]
        read_only_fields = ["date_precision", "date_locked"]

    def get_sources(self, film) -> list[dict]:
        return [
            {"source": s.source, "url": s.url, "last_seen": s.last_seen} for s in film.sources.all()
        ]

    def validate(self, attrs):
        if "release_date" in attrs:
            attrs["date_locked"] = attrs["release_date"] is not None
            attrs["date_precision"] = Precision.DAY
        return attrs
