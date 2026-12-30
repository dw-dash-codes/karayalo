import time

from django.core.management.base import BaseCommand

from karayalo.notifications.jobs import run_next_job
from karayalo.notifications.tidy import tidy

ONE_DAY = 24 * 60 * 60


class Command(BaseCommand):
    help = "Send waiting emails and do other background work."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true", help="Keep running.")

    def handle(self, *args, loop, **options):
        tidied = None
        while True:
            if tidied is None or time.monotonic() - tidied > ONE_DAY:
                tidy()
                tidied = time.monotonic()
            count = 0
            while run_next_job():
                count += 1
            if count or not loop:
                self.stdout.write(f"Jobs run: {count}")
            if not loop:
                return
            time.sleep(5)
