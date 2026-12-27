"""Creates the first Super Admin. The password is prompted for, never passed as an argument."""

import getpass
import os

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.accounts import services
from apps.accounts.models import Role, User


class Command(BaseCommand):
    help = "Create a Super Admin account."

    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, email: str, **options):
        if User.objects.filter(email__iexact=email).exists():
            raise CommandError("That user already exists.")
        password = os.environ.get("SUPER_ADMIN_PASSWORD") or getpass.getpass("Password: ")
        try:
            validate_password(password, User(email=email))
            services.create_user(
                actor=None, ip=None, email=email, password=password, role=Role.SUPER_ADMIN
            )
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error
        self.stdout.write("Super Admin created.")
