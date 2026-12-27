from django.db import models


class AuditLog(models.Model):
    """Append-only. A database trigger rejects changes; each row hashes the one before."""

    created_at = models.DateTimeField()
    # Plain values, not a foreign key: nothing may ever rewrite an audit row.
    actor_id = models.UUIDField(null=True)
    actor_email = models.CharField(max_length=254, blank=True)
    action = models.CharField(max_length=64)
    target_type = models.CharField(max_length=64, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    metadata = models.JSONField(default=dict)
    ip = models.GenericIPAddressField(null=True)
    previous_hash = models.CharField(max_length=64, blank=True)
    entry_hash = models.CharField(max_length=64, unique=True)

    class Meta:
        indexes = [models.Index(fields=["action", "-id"])]
