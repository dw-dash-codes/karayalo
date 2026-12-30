from django.conf import settings
from django.db import models
from django.db.models import Avg, Count, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from karayalo.listings.models import Listing
from karayalo.rentals.models import Message, Rental


class ReviewQuerySet(models.QuerySet):
    def visible(self):
        """The only reviews anyone but their author may see."""
        return self.filter(visible_from__lte=timezone.now(), hidden_at=None)

    def summary(self):
        return self.aggregate(average=Avg("rating"), count=Count("pk"))


class Review(models.Model):
    """What one person says about the other after a rental."""

    class Rating(models.IntegerChoices):
        EXCELLENT = 5, _("5, excellent")
        GOOD = 4, _("4, good")
        OKAY = 3, _("3, okay")
        POOR = 2, _("2, poor")
        BAD = 1, _("1, bad")

    rental = models.ForeignKey(Rental, models.CASCADE, related_name="reviews")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="reviews_written"
    )
    subject = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="reviews_received"
    )
    rating = models.PositiveSmallIntegerField(_("rating"), choices=Rating)
    text = models.TextField(_("words"), max_length=1000, blank=True)
    written_at = models.DateTimeField(default=timezone.now)
    # Empty while a dispute holds the review back.
    visible_from = models.DateTimeField(null=True, blank=True)
    hidden_at = models.DateTimeField(null=True, blank=True)

    objects = ReviewQuerySet.as_manager()

    class Meta:
        ordering = ["-visible_from", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["rental", "author"], name="one_review_each"),
            models.CheckConstraint(
                condition=Q(rating__gte=1, rating__lte=5), name="rating_from_one_to_five"
            ),
        ]

    def __str__(self):
        return f"{self.author}: {self.rating}"

    @property
    def is_visible(self):
        return (
            self.hidden_at is None
            and self.visible_from is not None
            and self.visible_from <= timezone.now()
        )


class Report(models.Model):
    """Something a moderator should look at. An appeal is a report about your own suspension."""

    class Kind(models.TextChoices):
        LISTING = "listing", _("Item")
        PERSON = "person", _("Profile")
        MESSAGE = "message", _("Message")
        REVIEW = "review", _("Review")
        APPEAL = "appeal", _("Appeal")

    class Reason(models.TextChoices):
        SCAM = "scam", _("Scam or fake")
        THREAT = "threat", _("Harassment or threats")
        OFFENSIVE = "offensive", _("Offensive content")
        BANNED = "banned", _("Not allowed here, or unsafe")
        WRONG = "wrong", _("Wrong or misleading")
        OTHER = "other", _("Something else")

    kind = models.CharField(max_length=10, choices=Kind)
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="reports_made"
    )
    # Whoever is responsible for what was reported.
    person = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="reports_received"
    )
    listing = models.ForeignKey(Listing, models.SET_NULL, null=True, blank=True, related_name="+")
    message = models.ForeignKey(Message, models.SET_NULL, null=True, blank=True, related_name="+")
    review = models.ForeignKey(Review, models.SET_NULL, null=True, blank=True, related_name="+")
    # The text as it was when reported. Later edits do not remove the evidence.
    copy = models.TextField(blank=True)
    reason = models.CharField(_("reason"), max_length=10, choices=Reason, blank=True)
    text = models.TextField(max_length=2000, blank=True)
    made_at = models.DateTimeField(default=timezone.now)

    handled_at = models.DateTimeField(null=True, blank=True, db_index=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, null=True, blank=True, related_name="+"
    )
    led_to_action = models.BooleanField(default=False)

    class Meta:
        ordering = ["made_at"]

    def __str__(self):
        return f"{self.get_kind_display()}: {self.person}"

    @property
    def target(self):
        """What was reported, or None when it no longer exists."""
        if self.kind in (self.Kind.PERSON, self.Kind.APPEAL):
            return self.person
        return getattr(self, self.kind)


class AuditEntry(models.Model):
    """What a moderator did, to whom, when and why. Rows are added and never changed."""

    class Action(models.TextChoices):
        APPROVED = "approved", _("Approved to join")
        DISMISSED = "dismissed", _("Took no action on a report")
        HIDDEN = "hidden", _("Hid content")
        SHOWN = "shown", _("Showed content again")
        WARNED = "warned", _("Warned")
        SUSPENDED = "suspended", _("Suspended")
        BANNED = "banned", _("Banned")
        LIFTED = "lifted", _("Ended the suspension")
        APPEAL_REFUSED = "appeal_refused", _("Refused an appeal")
        MESSAGES_READ = "messages_read", _("Opened a private conversation")

    action = models.CharField(max_length=20, choices=Action)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="+")
    person = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="moderation_history"
    )
    report = models.ForeignKey(Report, models.SET_NULL, null=True, blank=True, related_name="+")
    # What the action was about, such as an item's title.
    target = models.CharField(max_length=200, blank=True)
    reason = models.TextField(blank=True)
    until = models.DateTimeField(null=True, blank=True)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-at", "-pk"]
        verbose_name = _("moderator action")
        verbose_name_plural = _("moderator actions")

    def __str__(self):
        return f"{self.get_action_display()}: {self.person}"
