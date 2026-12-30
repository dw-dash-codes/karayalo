"""Small helpers shared by the tests."""

import io
import zoneinfo
from datetime import datetime, timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from karayalo.notifications.jobs import run_next_job
from karayalo.rentals import services
from karayalo.rentals.models import ConditionRecord, Rental

CENTRE = (Decimal("33.65"), Decimal("73.05"))


def photo(name="suit.jpg", kind="JPEG", size=(800, 600), exif=None):
    data = io.BytesIO()
    Image.new("RGB", size, "navy").save(data, kind, **({"exif": exif} if exif else {}))
    return SimpleUploadedFile(name, data.getvalue())


def day(offset):
    return timezone.localdate() + timedelta(days=offset)


def run_jobs():
    while run_next_job():
        pass


KARACHI = zoneinfo.ZoneInfo("Asia/Karachi")
HANDOVER, RETURN = ConditionRecord.Stage


class Clock:
    """Every test starts at noon on the same Wednesday."""

    def __init__(self):
        self.time = datetime(2027, 3, 10, 12, tzinfo=KARACHI)

    def forward(self, **amount):
        self.time += timedelta(**amount)

    def live(self, days):
        """Let days pass the way they do on a server, with jobs running every few hours."""
        for _step in range(days * 4):
            self.forward(hours=6)
            run_jobs()


def fresh(rental):
    return Rental.objects.get(pk=rental.pk)


def hand_over(rental):
    services.record_condition(rental, rental.owner, HANDOVER, [photo()], settled=True)
    services.confirm_condition(rental, rental.borrower, HANDOVER, settled=True)


def bring_back(rental):
    services.record_condition(rental, rental.borrower, RETURN, [photo()])
    services.confirm_condition(rental, rental.owner, RETURN, settled=True)


def subjects(mailoutbox, person):
    """What this person was emailed about their rentals."""
    mine = [message.subject for message in mailoutbox if message.to == [person.email]]
    return [subject for subject in mine if not subject.startswith("New sign-in")]


def url(page, rental):
    return reverse(f"rentals:{page}", args=[rental.public_id])
