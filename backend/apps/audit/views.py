from rest_framework import serializers
from rest_framework.generics import ListAPIView

from apps.accounts.permissions import IsSuperAdmin
from apps.audit.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = [
            "id",
            "created_at",
            "actor_id",
            "actor_email",
            "action",
            "target_type",
            "target_id",
            "metadata",
            "ip",
            "entry_hash",
        ]


class AuditLogListView(ListAPIView):
    permission_classes = [IsSuperAdmin]
    serializer_class = AuditLogSerializer
    queryset = AuditLog.objects.all()
