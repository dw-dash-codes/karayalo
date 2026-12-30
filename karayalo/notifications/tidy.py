"""Once a day, delete records that nobody needs any more."""

from datetime import timedelta

from allauth.usersessions.models import UserSession
from django.contrib.sessions.models import Session
from django.utils import timezone

from karayalo.accounts.models import BlockedAddress, User

from .models import Job

DONE_JOBS_KEPT = timedelta(days=30)
UNCONFIRMED_KEPT = timedelta(days=7)


def tidy():
    now = timezone.now()
    Job.objects.filter(status=Job.Status.DONE, run_at__lt=now - DONE_JOBS_KEPT).delete()
    BlockedAddress.objects.filter(until__lte=now).delete()

    # The list of signed-in devices holds network addresses, so it ends with the sign-in.
    Session.objects.filter(expire_date__lt=now).delete()
    signed_in = Session.objects.values("session_key")
    UserSession.objects.exclude(session_key__in=signed_in).delete()

    # Someone typed an address when joining and never confirmed it. It may not be theirs.
    never_confirmed = User.objects.filter(
        date_joined__lt=now - UNCONFIRMED_KEPT, last_login=None, is_staff=False, deleted_at=None
    ).exclude(emailaddress__verified=True)
    never_confirmed.delete()
