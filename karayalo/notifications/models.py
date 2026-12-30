from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Job(models.Model):
    """Work to do outside a page request, such as sending email.

    A job is saved in the same transaction as the change that caused it, so
    neither can exist without the other.
    """

    class Status(models.TextChoices):
        WAITING = "waiting", _("Waiting")
        DONE = "done", _("Done")
        FAILED = "failed", _("Failed")

    kind = models.CharField(max_length=60)
    payload = models.JSONField(default=dict)
    run_at = models.DateTimeField(default=timezone.now)
    attempts = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status, default=Status.WAITING)
    last_error = models.TextField(blank=True)

    class Meta:
        ordering = ["run_at"]
        indexes = [models.Index(fields=["status", "run_at"], name="job_due")]

    def __str__(self):
        return f"{self.kind} ({self.status})"
