from django.core.management.base import BaseCommand, CommandError

from apps.audit.models import AuditLog
from apps.audit.services import verify_chain


class Command(BaseCommand):
    help = "Check the audit log hash chain."

    def handle(self, *args, **options):
        bad = verify_chain()
        if bad is not None:
            raise CommandError(f"Audit chain broken at row {bad}.")
        last = AuditLog.objects.order_by("-id").first()
        self.stdout.write(f"Audit chain intact. Latest hash: {last.entry_hash if last else '-'}")
