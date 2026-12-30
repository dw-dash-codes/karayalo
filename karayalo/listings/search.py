"""Finding items. Saved searches use the same code, so results always agree."""

from datetime import date

from django.contrib.postgres.fields import DateRangeField
from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.db.models import (
    Case,
    DateField,
    Exists,
    F,
    FloatField,
    Func,
    OuterRef,
    Q,
    Value,
    When,
)
from django.db.models.functions import ACos, Cast, Cos, Least, Radians, Sin
from django.utils import timezone

from karayalo.community.models import Community

from .models import CalendarHold, Listing, ListingAnswer
from .services import last_open_day

NEWEST, NEAREST, CHEAPEST = "newest", "nearest", "cheapest"


def distance_from(latitude, longitude):
    """Kilometres between an item and a fixed point. Empty when the item has no point."""

    def number(value):
        return Cast(value, FloatField())

    here, there = Radians(number(Value(latitude))), Radians(number("latitude"))
    across = Radians(number("longitude")) - Radians(number(Value(longitude)))
    cosine = Sin(here) * Sin(there) + Cos(here) * Cos(there) * Cos(across)
    # Rounding can push the value just past 1, which would be an error.
    return Case(
        When(latitude=None, then=None),
        default=ACos(Least(cosine, Value(1.0))) * Value(6371.0),
        output_field=FloatField(),
    )


def search(filters, near, items=None):
    """Return public items that match.

    filters: words, category (slug), start, end, distance (km), max_price (smallest
    unit) and sort. Leave out or use None for anything not chosen.
    near: (latitude, longitude) to measure distance from.
    """
    items = (Listing.objects.all() if items is None else items).public()
    items = items.annotate(distance=distance_from(*near))
    order = []

    if words := filters.get("words"):
        # English word forms ("suits" finds "suit"), or every word appearing as typed.
        vector = SearchVector("title", weight="A", config="english") + SearchVector(
            "description", weight="C", config="english"
        )
        query = SearchQuery(words, config="english", search_type="websearch")
        as_typed = Q()
        for word in words.split():
            answers = ListingAnswer.objects.filter(listing=OuterRef("pk"), value__iexact=word)
            as_typed &= (
                Q(title__icontains=word)
                | Q(description__icontains=word)
                | Q(category__name__icontains=word)
                | Exists(answers)
            )
        items = items.annotate(vector=vector, rank=SearchRank(vector, query)).filter(
            Q(vector=query) | as_typed
        )
        order = ["-rank"]

    if category := filters.get("category"):
        items = items.filter(category__slug=category)

    if (max_price := filters.get("max_price")) is not None:
        items = items.filter(daily_price__lte=max_price, currency=Community.load().currency)

    if distance := filters.get("distance"):
        items = items.filter(distance__lte=distance)

    start, end = filters.get("start"), filters.get("end")
    if start and end:
        if start < timezone.localdate() or end > last_open_day():
            return items.none()
        length = (end - start).days + 1
        # The item's own cleaning days must be free as well.
        needed = Func(
            Cast(Value(start), DateField()),
            Cast(Value(end), DateField()) + OuterRef("gap_days") + Value(1),
            Value("[)"),
            function="daterange",
            output_field=DateRangeField(),
        )
        busy = CalendarHold.objects.filter(listing=OuterRef("pk"), days__overlap=needed)
        items = items.filter(min_days__lte=length, max_days__gte=length).exclude(Exists(busy))

    sort = filters.get("sort")
    if sort == NEAREST:
        order = [F("distance").asc(nulls_last=True)]
    elif sort == CHEAPEST:
        order = ["daily_price"]
    elif sort == NEWEST:
        order = []
    return items.order_by(*order, "-published_at", "-pk")


def to_json(filters):
    """Keep only what describes the search, in a form that can be stored."""
    kept = {
        key: value.isoformat() if isinstance(value, date) else value
        for key, value in filters.items()
        if value not in (None, "") and key != "sort"
    }
    return dict(sorted(kept.items()))


def from_json(stored):
    return {
        key: date.fromisoformat(value) if key in ("start", "end") else value
        for key, value in stored.items()
    }
