from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from dashboard.demo_accounts import (
    DEMO_ADMIN_PASSWORD,
    DEMO_ADMIN_USERNAME,
    DEMO_USER_PASSWORD,
    DEMO_USER_USERNAME,
)


class Command(BaseCommand):
    help = "Create development-only demo user and admin accounts."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(
                "Demo accounts are disabled when DEBUG=False."
            )

        user_model = get_user_model()
        accounts = (
            {
                "username": DEMO_USER_USERNAME,
                "password": DEMO_USER_PASSWORD,
                "email": "demo-user@example.test",
                "first_name": "Demo User",
                "admin": False,
            },
            {
                "username": DEMO_ADMIN_USERNAME,
                "password": DEMO_ADMIN_PASSWORD,
                "email": "demo-admin@example.test",
                "first_name": "Demo Admin",
                "admin": True,
            },
        )

        with transaction.atomic():
            for account in accounts:
                username = account["username"]
                if user_model.objects.filter(username=username).exists():
                    self.stdout.write(
                        self.style.WARNING(
                            f"{username} already exists; left unchanged."
                        )
                    )
                    continue

                account = account.copy()
                password = account.pop("password")
                is_admin = account.pop("admin")
                if is_admin:
                    user = user_model.objects.create_superuser(
                        password=password,
                        **account,
                    )
                else:
                    user = user_model.objects.create_user(
                        password=password,
                        **account,
                    )
                self.stdout.write(
                    self.style.SUCCESS(f"Created {user.username}.")
                )

        self.stdout.write(
            "Development credentials:\n"
            f"  User:  {DEMO_USER_USERNAME} / {DEMO_USER_PASSWORD}\n"
            f"  Admin: {DEMO_ADMIN_USERNAME} / {DEMO_ADMIN_PASSWORD}\n"
            "Do not use these accounts in production."
        )
