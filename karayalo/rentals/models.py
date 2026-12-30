import uuid
from datetime import timedelta

from django.conf import settings
from django.core.files.storage import storages
from django.db import models
from django.db.backends.postgresql.psycopg_any import DateRange
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from karayalo.listings.models import CalendarHold, Listing

MAX_CONDITION_PHOTOS = 8
PROBLEM_DAYS = 7
REVIEW_DAYS = 14


class RentalQuerySet(models.QuerySet):
    def for_person(self, person):
        """The only way pages find a rental, so that nobody opens someone else's."""
        return self.filter(Q(owner=person) | Q(borrower=person))


class Rental(models.Model):
    """One request to rent one item, from the first message to the end.

    Only services.py changes the state.
    """

    class State(models.TextChoices):
        REQUESTED = "requested", _("Waiting for an answer")
        DECLINED = "declined", _("Declined")
        WITHDRAWN = "withdrawn", _("Withdrawn")
        EXPIRED = "expired", _("Not answered in time")
        APPROVED = "approved", _("Approved")
        CANCELLED = "cancelled", _("Cancelled")
        HANDED_OVER = "handed_over", _("With the borrower")
        RETURNED = "returned", _("Returned")
        DISPUTED = "disputed", _("With a moderator")
        RESOLVED = "resolved", _("Decided by a moderator")

    class Attention(models.TextChoices):
        """Why a moderator should look at this rental."""

        PROBLEM = "problem", _("There is a problem to settle")
        UNCONFIRMED = "unconfirmed", _("A step was not confirmed for seven days")
        OVERDUE = "overdue", _("The item is overdue")

    # Nothing else is reserved, on loan or being looked at.
    UNFINISHED = [State.APPROVED, State.HANDED_OVER, State.DISPUTED]

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    listing = models.ForeignKey(
        Listing, models.SET_NULL, null=True, blank=True, related_name="rentals"
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="rentals_as_owner"
    )
    borrower = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="rentals_as_borrower"
    )
    state = models.CharField(
        _("state"), max_length=12, choices=State, default=State.REQUESTED, db_index=True
    )
    first_day = models.DateField(_("first day"))
    last_day = models.DateField(_("last day"))
    hold = models.OneToOneField(CalendarHold, models.SET_NULL, null=True, blank=True)

    # Copied when the request is sent, so later edits to the item change nothing here.
    title = models.CharField(max_length=80)
    condition = models.CharField(max_length=10, choices=Listing.Condition)
    description = models.TextField()
    area = models.CharField(max_length=80)
    currency = models.CharField(max_length=3)
    daily_price = models.PositiveBigIntegerField()
    deposit = models.PositiveBigIntegerField()
    replacement_value = models.PositiveBigIntegerField()
    gap_days = models.PositiveSmallIntegerField(default=0)

    meeting_place = models.TextField(_("meeting place"), max_length=300, blank=True)

    requested_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    returned_at = models.DateTimeField(null=True, blank=True)
    # Set when nothing more is expected. Old messages and photos are deleted counting from here.
    closed_at = models.DateTimeField(null=True, blank=True)

    closing_reason = models.TextField(max_length=500, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, null=True, blank=True, related_name="+"
    )
    cancelled_late = models.BooleanField(default=False)
    # The person before this one has not brought the item back.
    item_is_late = models.BooleanField(default=False)

    attention = models.CharField(max_length=12, choices=Attention, blank=True)
    attention_since = models.DateTimeField(null=True, blank=True)

    owner_read_at = models.DateTimeField(null=True, blank=True)
    borrower_read_at = models.DateTimeField(null=True, blank=True)

    objects = RentalQuerySet.as_manager()

    class Meta:
        ordering = ["-requested_at"]
        verbose_name = _("rental")
        verbose_name_plural = _("rentals")
        constraints = [
            models.CheckConstraint(condition=~Q(owner=F("borrower")), name="not_your_own_item"),
            models.CheckConstraint(
                condition=Q(last_day__gte=F("first_day")), name="rental_days_in_order"
            ),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("rentals:detail", args=[self.public_id])

    def other(self, person):
        return self.borrower if person == self.owner else self.owner

    @property
    def days(self):
        """The days to reserve, with the owner's cleaning days at the end."""
        return DateRange(self.first_day, self.last_day + timedelta(days=1 + self.gap_days))

    @property
    def length(self):
        return (self.last_day - self.first_day).days + 1

    @property
    def rent(self):
        return self.daily_price * self.length

    @property
    def total(self):
        return self.rent + self.deposit

    @property
    def days_late(self):
        """How many days past the last day. Overdue is worked out and never stored."""
        if self.state != self.State.HANDED_OVER:
            return 0
        return max(0, (timezone.localdate() - self.last_day).days)

    @property
    def handover(self):
        return self._record(ConditionRecord.Stage.HANDOVER)

    @property
    def return_record(self):
        return self._record(ConditionRecord.Stage.RETURN)

    def _record(self, stage):
        return next((record for record in self.records.all() if record.stage == stage), None)

    @property
    def handover_is_open(self):
        """People may meet the evening before."""
        return timezone.localdate() >= self.first_day - timedelta(days=1)

    @property
    def handover_is_missing(self):
        """No handover by the end of the day after the first day."""
        return (
            self.state == self.State.APPROVED
            and self.handover is None
            and timezone.localdate() > self.first_day + timedelta(days=1)
        )

    @property
    def problem_deadline(self):
        return self.returned_at + timedelta(days=PROBLEM_DAYS) if self.returned_at else None

    @property
    def can_report_problem(self):
        if self.state == self.State.APPROVED:
            return self.handover is not None and self.attention != self.Attention.PROBLEM
        if self.state == self.State.RETURNED:
            return timezone.now() < self.problem_deadline
        return self.state == self.State.HANDED_OVER

    @property
    def can_message(self):
        if self.state == self.State.RETURNED:
            return timezone.now() < self.problem_deadline
        return self.state == self.State.REQUESTED or self.state in self.UNFINISHED

    @property
    def review_deadline(self):
        """Reviews open when a rental ends. Set only for rentals that took place."""
        if self.state in (self.State.RETURNED, self.State.RESOLVED):
            return self.closed_at + timedelta(days=REVIEW_DAYS)
        return None

    def review_by(self, person):
        return next(
            (review for review in self.reviews.all() if review.author_id == person.pk), None
        )

    def can_review(self, person):
        deadline = self.review_deadline
        return bool(
            deadline
            and timezone.now() < deadline
            and self.review_by(person) is None
            and person.is_member
            and self.other(person).deleted_at is None
        )


class ConditionRecord(models.Model):
    """What the item looked like when it changed hands. One person records, the other confirms."""

    class Stage(models.TextChoices):
        HANDOVER = "handover", _("Handover")
        RETURN = "return", _("Return")

    rental = models.ForeignKey(Rental, models.CASCADE, related_name="records")
    stage = models.CharField(max_length=10, choices=Stage)
    notes = models.TextField(_("notes"), max_length=1000, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="+")
    recorded_at = models.DateTimeField(default=timezone.now)
    # Empty when a moderator completed the step. Nobody confirms on someone else's behalf.
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, null=True, blank=True, related_name="+"
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)
    # Each person says separately whether the money changed hands.
    recorder_settled = models.BooleanField(default=False)
    confirmer_settled = models.BooleanField(default=False)

    class Meta:
        ordering = ["recorded_at"]
        constraints = [
            models.UniqueConstraint(fields=["rental", "stage"], name="one_record_per_stage"),
        ]

    def __str__(self):
        return f"{self.get_stage_display()}: {self.rental}"


def private_storage():
    return storages["private"]


class ConditionPhoto(models.Model):
    """Kept in private storage and shown only through a page that checks who is asking."""

    record = models.ForeignKey(ConditionRecord, models.CASCADE, related_name="photos")
    image = models.FileField(upload_to="condition/", storage=private_storage)
    width = models.PositiveSmallIntegerField()
    height = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return f"{self.record}, {self.pk}"


class Message(models.Model):
    rental = models.ForeignKey(Rental, models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="+")
    text = models.TextField(_("message"), max_length=2000)
    sent_at = models.DateTimeField(default=timezone.now)
    hidden_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["sent_at", "pk"]

    def __str__(self):
        return f"{self.sender}, {self.sent_at:%Y-%m-%d %H:%M}"


class RentalEvent(models.Model):
    """What happened, who did it and why. Rows are added and never changed."""

    class Kind(models.TextChoices):
        REQUESTED = "requested", _("Request sent")
        APPROVED = "approved", _("Approved")
        DECLINED = "declined", _("Declined")
        WITHDRAWN = "withdrawn", _("Request withdrawn")
        EXPIRED = "expired", _("Request ran out of time")
        CANCELLED = "cancelled", _("Cancelled")
        HANDOVER_RECORDED = "handover_recorded", _("Handover recorded")
        HANDED_OVER = "handed_over", _("Handover confirmed")
        RETURN_RECORDED = "return_recorded", _("Return recorded")
        RETURNED = "returned", _("Return confirmed")
        RECORD_REMOVED = "record_removed", _("Record taken back")
        PROBLEM = "problem", _("Problem reported")
        DISPUTED = "disputed", _("Passed to a moderator")
        RESOLVED = "resolved", _("Decided by a moderator")
        CHECKED = "checked", _("Checked by a moderator")
        MESSAGES_READ = "messages_read", _("Messages opened by a moderator")

    rental = models.ForeignKey(Rental, models.CASCADE, related_name="events")
    kind = models.CharField(max_length=20, choices=Kind)
    # Empty when the software did it.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, null=True, blank=True, related_name="+"
    )
    text = models.TextField(blank=True)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["at", "pk"]

    def __str__(self):
        return f"{self.get_kind_display()}: {self.rental}"
