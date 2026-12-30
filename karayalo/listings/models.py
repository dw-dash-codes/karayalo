import uuid

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeOperators
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count, F, Func, OuterRef, Q, Subquery, Value
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from karayalo.accounts.models import User

MAX_PHOTOS = 8


# A photo for each category that comes with the software. New ones get the general photo.
CATEGORY_PHOTOS = {
    "event-clothing": "dress",
    "shoes": "shoes",
    "bags-accessories": "handbag",
    "party-events": "lights",
    "sound-light": "speaker",
    "cooking-serving": "grill",
    "games-hobbies": "chess",
    "camping-outdoors": "tent",
    "tools": "drill",
}


class Category(models.Model):
    name = models.CharField(_("name"), max_length=60, unique=True)
    slug = models.SlugField(_("web name"), unique=True)
    position = models.PositiveSmallIntegerField(_("position"), default=0)
    is_active = models.BooleanField(
        _("in use"),
        default=True,
        help_text=_("Clear this to stop new listings here. Existing listings stay."),
    )

    class Meta:
        ordering = ["position", "name"]
        verbose_name = _("category")
        verbose_name_plural = _("categories")

    def __str__(self):
        return self.name

    @property
    def photo(self):
        return f"img/photos/{CATEGORY_PHOTOS.get(self.slug, 'handover')}.webp"


class CategoryQuestion(models.Model):
    """An extra question for one category, such as the size of a dress."""

    category = models.ForeignKey(Category, models.CASCADE, related_name="questions")
    label = models.CharField(_("question"), max_length=60)
    choices = models.TextField(
        _("choices"), blank=True, help_text=_("One per line. Leave empty for a text answer.")
    )
    is_required = models.BooleanField(_("required"), default=True)
    position = models.PositiveSmallIntegerField(_("position"), default=0)

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = _("question")
        verbose_name_plural = _("questions")

    def __str__(self):
        return self.label

    @property
    def choice_list(self):
        return [line.strip() for line in self.choices.splitlines() if line.strip()]


class ListingQuerySet(models.QuerySet):
    def public(self):
        """Items that anyone may see."""
        return self.filter(
            status=Listing.Status.ACTIVE, hidden_at=None, owner__in=User.objects.members()
        )

    def visible_to(self, person):
        """Public items, without those of people who blocked this person or were blocked."""
        items = self.public()
        if person.is_authenticated:
            items = items.exclude(owner__in=User.objects.out_of_contact_with(person))
        return items

    def for_cards(self):
        from karayalo.trust.models import Review

        reviews = Review.objects.visible().filter(subject=OuterRef("owner")).order_by()
        summary = reviews.values("subject").annotate(average=Avg("rating"), count=Count("pk"))
        return (
            self.select_related("owner", "category")
            .prefetch_related("photos")
            .annotate(
                owner_rating=Subquery(summary.values("average")),
                owner_reviews=Subquery(summary.values("count")),
            )
        )


class Listing(models.Model):
    """One physical item."""

    class Status(models.TextChoices):
        DRAFT = "draft", _("Not finished")
        ACTIVE = "active", _("Listed")
        PAUSED = "paused", _("Paused")

    class Condition(models.TextChoices):
        NEW = "new", _("New")
        LIKE_NEW = "like_new", _("Like new")
        GOOD = "good", _("Good")
        WORN = "worn", _("Worn, but works well")

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="listings")
    category = models.ForeignKey(Category, models.PROTECT, related_name="listings")
    status = models.CharField(
        _("status"), max_length=10, choices=Status, default=Status.DRAFT, db_index=True
    )

    title = models.CharField(_("title"), max_length=80, blank=True)
    condition = models.CharField(_("condition"), max_length=10, choices=Condition, blank=True)
    description = models.TextField(_("description"), max_length=2000, blank=True)

    currency = models.CharField(_("currency"), max_length=3)
    daily_price = models.PositiveBigIntegerField(_("daily price"), default=0)
    deposit = models.PositiveBigIntegerField(_("deposit"), default=0)
    replacement_value = models.PositiveBigIntegerField(_("replacement value"), default=0)

    min_days = models.PositiveSmallIntegerField(
        _("shortest rental"),
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(90)],
    )
    max_days = models.PositiveSmallIntegerField(
        _("longest rental"),
        default=14,
        validators=[MinValueValidator(1), MaxValueValidator(90)],
    )
    gap_days = models.PositiveSmallIntegerField(
        _("days between rentals"), default=0, validators=[MaxValueValidator(30)]
    )

    area = models.CharField(_("area"), max_length=80, blank=True)
    # Two decimal places is about one kilometre, so the exact address is never stored.
    latitude = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    longitude = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(_("first listed"), null=True, blank=True, db_index=True)
    # Set when a moderator hides the item. The owner sees the reason and cannot list it again.
    hidden_at = models.DateTimeField(_("hidden by a moderator"), null=True, blank=True)
    hidden_reason = models.TextField(blank=True)

    objects = ListingQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("listing")
        verbose_name_plural = _("listings")
        constraints = [
            models.CheckConstraint(
                condition=Q(deposit__lte=F("replacement_value")),
                name="deposit_within_replacement_value",
            ),
            models.CheckConstraint(
                condition=Q(min_days__gte=1, max_days__gte=F("min_days")),
                name="rental_length_in_order",
            ),
        ]

    def __str__(self):
        return self.title or str(_("Unfinished item"))

    def get_absolute_url(self):
        return reverse("listings:detail", args=[self.public_id])

    @property
    def cover(self):
        """The first photo. Uses prefetched photos when they are there."""
        return next(iter(self.photos.all()), None)

    @property
    def is_free(self):
        return self.daily_price == 0


class ListingPhoto(models.Model):
    listing = models.ForeignKey(Listing, models.CASCADE, related_name="photos")
    image = models.FileField(upload_to="listings/")
    small = models.FileField(upload_to="listings/")
    width = models.PositiveSmallIntegerField()
    height = models.PositiveSmallIntegerField()
    description = models.CharField(_("what the photo shows"), max_length=120, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        verbose_name = _("photo")
        verbose_name_plural = _("photos")

    def __str__(self):
        return self.alt

    @property
    def alt(self):
        return self.description or self.listing.title or str(_("Photo of the item"))


class ListingAnswer(models.Model):
    listing = models.ForeignKey(Listing, models.CASCADE, related_name="answers")
    question = models.ForeignKey(CategoryQuestion, models.CASCADE, related_name="answers")
    value = models.CharField(max_length=80)

    class Meta:
        ordering = ["question__position", "question_id"]
        constraints = [
            models.UniqueConstraint(fields=["listing", "question"], name="one_answer_per_question")
        ]

    def __str__(self):
        return f"{self.question}: {self.value}"


class CalendarHold(models.Model):
    """Days when an item is not free. Rentals and owner blocks share this table.

    The database refuses two holds that overlap for the same item, even when two
    requests arrive at the same moment.
    """

    class Kind(models.TextChoices):
        BLOCK = "block", _("Blocked by the owner")
        RENTAL = "rental", _("Rented")

    listing = models.ForeignKey(Listing, models.CASCADE, related_name="holds")
    days = DateRangeField(_("days"))
    kind = models.CharField(max_length=10, choices=Kind)

    class Meta:
        ordering = ["days"]
        constraints = [
            # The listing is compared as a one-number range, which needs no extension.
            ExclusionConstraint(
                name="no_overlapping_holds",
                expressions=[
                    (
                        Func(F("listing_id"), F("listing_id"), Value("[]"), function="int8range"),
                        RangeOperators.OVERLAPS,
                    ),
                    ("days", RangeOperators.OVERLAPS),
                ],
            ),
        ]

    def __str__(self):
        return f"{self.get_kind_display()}: {self.days}"


class SavedSearch(models.Model):
    """Search again whenever something new is listed, and email the person."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.CASCADE, related_name="saved_searches"
    )
    filters = models.JSONField()
    # Where distance is measured from. Kept here because the person may move later.
    latitude = models.DecimalField(max_digits=5, decimal_places=2)
    longitude = models.DecimalField(max_digits=5, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)
    matches = models.ManyToManyField(Listing, related_name="+", blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "filters"], name="search_saved_once")
        ]

    def __str__(self):
        return f"{self.owner}: {self.filters}"
