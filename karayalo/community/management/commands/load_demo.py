import zoneinfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from karayalo.accounts.models import User
from karayalo.community.models import Community
from karayalo.demo.data import OPERATOR, PEOPLE
from karayalo.demo.load import email_of, load


class Command(BaseCommand):
    help = "Add made-up people, items and rentals, so that you can try everything at once."

    def handle(self, **options):
        if not settings.DEBUG:
            raise CommandError("This is only for development. Real people may use this site.")
        demo = [OPERATOR, *map(email_of, PEOPLE)]
        if User.objects.filter(email__in=demo).exists():
            raise CommandError("The demo is already loaded. Sign in as zara@example.org.")
        with timezone.override(zoneinfo.ZoneInfo(Community.load().time_zone)):
            load()
        self.stdout.write(self.style.SUCCESS("The demo is ready. Sign in with any of these:"))
        for name in PEOPLE:
            self.stdout.write(f"  {email_of(name)}")
        self.stdout.write(f"  {OPERATOR} (moderator and operator, needs an authenticator app)")
        self.stdout.write("The sign-in code appears in the terminal where the site is running.")
