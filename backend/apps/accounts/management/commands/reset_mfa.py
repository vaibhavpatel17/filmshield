"""Break-glass for a lost authenticator when no other Super Admin can help."""

from django.core.management.base import BaseCommand, CommandError

from apps.accounts import services
from apps.accounts.models import User


class Command(BaseCommand):
    help = "Remove a user's second factor so they can enrol again."

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, email: str, **options):
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            raise CommandError("No such user.")
        services.reset_mfa(actor=None, ip=None, user=user)
        self.stdout.write("MFA reset. The user enrols again at the next login.")
