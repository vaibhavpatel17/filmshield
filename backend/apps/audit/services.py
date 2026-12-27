import hashlib
import ipaddress
import json
from datetime import UTC

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from apps.audit.models import AuditLog

_CHAIN_LOCK = 0x46534844  # any constant; serialises writers so the chain cannot fork


def client_ip(request) -> str | None:
    raw = request.META.get("REMOTE_ADDR")
    if settings.TRUST_PROXY:
        raw = request.META.get("HTTP_X_REAL_IP", raw)
    try:
        return str(ipaddress.ip_address(raw))
    except ValueError:
        return None


def compute_hash(entry: AuditLog) -> str:
    payload = [
        entry.previous_hash,
        entry.created_at.astimezone(UTC).isoformat(),
        str(entry.actor_id or ""),
        entry.actor_email,
        entry.action,
        entry.target_type,
        entry.target_id,
        entry.metadata,
        entry.ip or "",
    ]
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


@transaction.atomic
def record(action: str, *, actor=None, target=None, ip=None, metadata=None) -> AuditLog:
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_CHAIN_LOCK])
    last = AuditLog.objects.order_by("-id").only("entry_hash").first()
    entry = AuditLog(
        created_at=timezone.now(),
        actor_id=getattr(actor, "pk", None),
        actor_email=getattr(actor, "email", ""),
        action=action,
        target_type=target._meta.label_lower if target is not None else "",
        target_id=str(target.pk) if target is not None else "",
        metadata=metadata or {},
        ip=ip,
        previous_hash=last.entry_hash if last else "",
    )
    entry.entry_hash = compute_hash(entry)
    entry.save(force_insert=True)
    return entry


def verify_chain() -> int | None:
    """Returns the ID of the first bad row, or None when the chain is intact.

    Removing the newest rows cannot be seen from the table alone; compare the
    latest hash with a copy kept elsewhere.
    """
    previous = ""
    for entry in AuditLog.objects.order_by("id").iterator():
        if entry.previous_hash != previous or compute_hash(entry) != entry.entry_hash:
            return entry.id
        previous = entry.entry_hash
    return None
