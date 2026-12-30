"""All rules for items, photos and calendars. Pages and admin actions call these."""

import calendar
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.backends.postgresql.psycopg_any import DateRange
from django.db.models import F, Max
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from karayalo.accounts.limits import spend
from karayalo.accounts.models import Usage, User
from karayalo.community.models import Community
from karayalo.images import open_photo, save_webp
from karayalo.notifications.jobs import enqueue

from .models import MAX_PHOTOS, CalendarHold, Listing, ListingPhoto

FURTHEST_DAYS = 365
# Items that were started but never listed. Each one stores photos.
MAX_DRAFTS = 20


def last_open_day():
    return timezone.localdate() + timedelta(days=FURTHEST_DAYS)


# Items and photos


@transaction.atomic
def create_draft(owner, category, uploads):
    # The lock makes two uploads at the same moment wait for each other.
    owner = User.objects.select_for_update(no_key=True).get(pk=owner.pk)
    if owner.listings.filter(status=Listing.Status.DRAFT).count() >= MAX_DRAFTS:
        raise ValidationError(
            _("You have %(max)d unfinished items. List or delete one first."),
            params={"max": MAX_DRAFTS},
        )
    listing = Listing.objects.create(
        owner=owner,
        category=category,
        currency=Community.load().currency,
        area=owner.area,
        latitude=owner.latitude,
        longitude=owner.longitude,
    )
    add_photos(listing, uploads)
    return listing


@transaction.atomic
def add_photos(listing, uploads):
    Listing.objects.select_for_update().get(pk=listing.pk)
    existing = listing.photos.count()
    if existing + len(uploads) > MAX_PHOTOS:
        raise ValidationError(
            _("An item can have up to %(max)d photos. This one has %(count)d."),
            params={"max": MAX_PHOTOS, "count": existing},
        )
    # Check every photo before saving any, so that a bad one leaves no files behind.
    pictures = [open_photo(upload) for upload in uploads]
    position = listing.photos.aggregate(last=Max("position"))["last"] or 0
    for offset, picture in enumerate(pictures, start=1):
        image, (width, height) = save_webp(picture, 1600)
        small, _size = save_webp(picture, 640)
        ListingPhoto.objects.create(
            listing=listing,
            image=image,
            small=small,
            width=width,
            height=height,
            position=position + offset,
        )


@transaction.atomic
def remove_photo(photo):
    listing = Listing.objects.select_for_update().get(pk=photo.listing_id)
    if listing.status != Listing.Status.DRAFT and listing.photos.count() == 1:
        raise ValidationError(_("Keep at least one photo. Add another before removing this one."))
    photo.delete()


@transaction.atomic
def make_cover(photo):
    ListingPhoto.objects.filter(listing=photo.listing_id).update(position=F("position") + 1)
    ListingPhoto.objects.filter(pk=photo.pk).update(position=0)


def missing_details(listing):
    """Why the item cannot be listed yet, in plain words."""
    problems = []
    if not listing.photos.exists():
        problems.append(_("Add at least one photo."))
    answered = set(listing.answers.values_list("question_id", flat=True))
    required = set(listing.category.questions.filter(is_required=True).values_list("pk", flat=True))
    complete = listing.title and listing.condition and listing.description and listing.area
    if not (complete and listing.replacement_value and required <= answered):
        problems.append(_("Fill in the details."))
    return problems


@transaction.atomic
def publish(listing):
    """List an item, or list it again after a pause."""
    if not listing.owner.is_approved:
        raise ValidationError(_("A moderator needs to approve your account first."))
    if not listing.owner.is_member:
        raise ValidationError(_("Your account cannot list items at the moment."))
    if listing.hidden_at:
        raise ValidationError(_("A moderator hid this item, so you cannot list it."))
    if problems := missing_details(listing):
        raise ValidationError(problems)
    first_time = listing.published_at is None
    listing.status = Listing.Status.ACTIVE
    if first_time:
        spend(listing.owner, Usage.Kind.LISTING)
        listing.published_at = timezone.now()
    listing.save(update_fields=["status", "published_at", "updated_at"])
    if first_time:
        enqueue("match_saved_searches", listing_id=listing.pk)


def pause(listing):
    if listing.status == Listing.Status.ACTIVE:
        listing.status = Listing.Status.PAUSED
        listing.save(update_fields=["status", "updated_at"])


@transaction.atomic
def change_category(listing, category):
    """The new category asks different questions, so the item waits until they are answered."""
    if category == listing.category:
        return
    listing.category = category
    if listing.status == Listing.Status.ACTIVE:
        listing.status = Listing.Status.PAUSED
    listing.save(update_fields=["category", "status", "updated_at"])
    listing.answers.all().delete()


@transaction.atomic
def delete_listing(listing):
    from karayalo.rentals.services import decline_open_requests

    Listing.objects.select_for_update().get(pk=listing.pk)
    if listing.rentals.filter(state__in=listing.rentals.model.UNFINISHED).exists():
        raise ValidationError(
            _("This item has a rental that is not finished. Pause it now and delete it later.")
        )
    decline_open_requests(listing, _("The owner removed this item."))
    listing.delete()


# Calendar


def block_dates(listing, first, last):
    """Mark days, including the first and last, when the owner needs the item."""
    try:
        with transaction.atomic():
            return CalendarHold.objects.create(
                listing=listing,
                days=DateRange(first, last + timedelta(days=1)),
                kind=CalendarHold.Kind.BLOCK,
            )
    except IntegrityError as error:
        raise ValidationError(
            _("Some of these days are already blocked or rented. Choose other days.")
        ) from error


def days_needed(listing, first, last):
    """The days a rental would reserve, with the owner's cleaning days at the end."""
    return DateRange(first, last + timedelta(days=1 + listing.gap_days))


def why_unavailable(listing, first, last):
    """Return a reason that these dates cannot be rented, or None if they can."""
    length = (last - first).days + 1
    if first < timezone.localdate():
        return _("The first day has already passed.")
    if last > last_open_day():
        return _("Choose dates within the next 12 months.")
    if length < listing.min_days:
        return ngettext(
            "The owner rents this for at least %(count)d day.",
            "The owner rents this for at least %(count)d days.",
            listing.min_days,
        ) % {"count": listing.min_days}
    if length > listing.max_days:
        return ngettext(
            "The owner rents this for up to %(count)d day.",
            "The owner rents this for up to %(count)d days.",
            listing.max_days,
        ) % {"count": listing.max_days}
    if listing.holds.filter(days__overlap=days_needed(listing, first, last)).exists():
        return _("The item is not free on all of these days.")
    return None


def cost(listing, first, last):
    days = (last - first).days + 1
    rent = listing.daily_price * days
    return {"days": days, "rent": rent, "total": rent + listing.deposit}


def calendar_months(listing, count=3):
    """Months for the item page. Each week is a list of days, with None outside the month."""
    today = timezone.localdate()
    first = today.replace(day=1)
    months = []
    holds = list(listing.holds.filter(days__endswith__gt=today).values_list("days", flat=True))
    for _month in range(count):
        weeks = []
        for week in calendar.Calendar().monthdatescalendar(first.year, first.month):
            weeks.append(
                [
                    {
                        "date": day,
                        "past": day < today,
                        "free": day >= today and not any(day in hold for hold in holds),
                    }
                    if day.month == first.month
                    else None
                    for day in week
                ]
            )
        months.append({"first": first, "weeks": weeks})
        first = (first + timedelta(days=32)).replace(day=1)
    return months


def upcoming_blocks(listing):
    """Blocked days that have not ended, with the last day as people would say it."""
    blocks = listing.holds.filter(
        kind=CalendarHold.Kind.BLOCK, days__endswith__gt=timezone.localdate()
    )
    return [
        {"pk": block.pk, "first": block.days.lower, "last": block.days.upper - timedelta(days=1)}
        for block in blocks
    ]
