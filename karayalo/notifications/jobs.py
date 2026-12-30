import logging
import zoneinfo
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from karayalo.community.models import Community

from .models import Job

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
_handlers = {}


def handles(kind):
    """Register the function that does one kind of job. It must be safe to run twice."""

    def register(function):
        _handlers[kind] = function
        return function

    return register


def enqueue(kind, run_at=None, **payload):
    return Job.objects.create(kind=kind, payload=payload, run_at=run_at or timezone.now())


def run_next_job():
    """Run one due job. Return False when nothing is due.

    The row stays locked while the job runs, so two workers never take the same one.
    """
    with transaction.atomic():
        job = (
            Job.objects.select_for_update(skip_locked=True)
            .filter(status=Job.Status.WAITING, run_at__lte=timezone.now())
            .first()
        )
        if job is None:
            return False
        job.attempts += 1
        try:
            # "Today" means today where the community is, as it does on every page.
            time_zone = zoneinfo.ZoneInfo(Community.load().time_zone)
            with timezone.override(time_zone), transaction.atomic():
                _handlers[job.kind](**job.payload)
        except Exception as error:
            logger.exception("Job %s (%s) failed", job.pk, job.kind)
            job.last_error = repr(error)[:2000]
            if job.attempts >= MAX_ATTEMPTS:
                job.status = Job.Status.FAILED
            else:
                job.run_at = timezone.now() + timedelta(minutes=5**job.attempts)
        else:
            job.status = Job.Status.DONE
            job.last_error = ""
        job.save()
    return True
