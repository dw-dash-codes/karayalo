from allauth.account.models import EmailAddress
from django.core.management.base import BaseCommand
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from karayalo.accounts.models import User


class Command(BaseCommand):
    help = "Give an email address full access to the admin site."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--name", default="Operator")

    @transaction.atomic
    def handle(self, *args, email, name, **options):
        email = email.strip().lower()
        validate_email(email)
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            user = User.objects.create_user(email, name)
        user.is_active = user.is_staff = user.is_superuser = True
        user.approved_at = user.approved_at or timezone.now()
        user.save()
        EmailAddress.objects.filter(user=user).exclude(email__iexact=email).update(primary=False)
        EmailAddress.objects.update_or_create(
            user=user, email=email, defaults={"verified": True, "primary": True}
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"{email} is an operator. Sign in, then set up two-factor sign-in to open /admin/."
            )
        )
