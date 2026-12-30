from django.db import connection
from django.http import HttpResponse
from django.shortcuts import render

from karayalo.accounts.models import User
from karayalo.listings.models import Category, Listing
from karayalo.listings.search import distance_from
from karayalo.listings.views import known_point
from karayalo.trust.models import Review

from .models import Community

ITEMS = 8


def kind_words(person):
    """Real reviews only. With none, the home page leaves this part out."""
    members = User.objects.members()
    if person.is_authenticated:
        members = members.exclude(pk__in=User.objects.out_of_contact_with(person))
    reviews = Review.objects.visible().filter(
        rating__gte=4, author__in=members, subject__in=members
    )
    return reviews.exclude(text="").select_related("author", "subject", "rental")[:3]


def items_for(request):
    """The closest items when we know where the person is, and the newest ones otherwise."""
    items = Listing.objects.visible_to(request.user).for_cards()
    known = known_point(request)
    if known:
        point, _name = known
        close = items.annotate(distance=distance_from(*point)).filter(
            distance__lte=Community.load().search_radius_km
        )
        if request.user.is_authenticated:
            close = close.exclude(owner=request.user)
        if close := close.order_by("distance", "-published_at")[:ITEMS]:
            return {"items": close, "near_name": known[1], "place_known": True}
    return {"items": items.order_by("-published_at")[:ITEMS], "place_known": bool(known)}


def home(request):
    context = {
        **items_for(request),
        "categories": Category.objects.filter(is_active=True)[:8],
        "reviews": kind_words(request.user),
    }
    return render(request, "home.html", context)


def health(request):
    """For hosting platforms: confirms that the app can reach its database."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return HttpResponse("ok", content_type="text/plain")
