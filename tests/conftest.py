import re
from importlib import import_module

import pytest
from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.apps import apps
from django.core.cache import cache
from django.core.files.storage import storages
from django.urls import reverse
from django.utils import timezone

from karayalo.accounts.models import User
from karayalo.community.models import Community
from karayalo.listings import services
from karayalo.listings.models import Category, Listing
from karayalo.rentals import services as rental_services

from .helpers import CENTRE, KARACHI, Clock, day, fresh, hand_over, photo


@pytest.fixture(autouse=True)
def fresh_limits():
    """Sign-in limits live in the cache and must not carry over between tests."""
    cache.clear()


@pytest.fixture(autouse=True)
def media(settings, tmp_path, monkeypatch):
    """Uploads go to a folder that belongs to one test."""
    settings.MEDIA_ROOT = tmp_path / "public"
    private = storages["private"]
    monkeypatch.setitem(private.__dict__, "base_location", str(tmp_path / "private"))
    monkeypatch.setitem(private.__dict__, "location", str(tmp_path / "private"))
    return tmp_path


@pytest.fixture
def community(db):
    # Tests that commit for real empty every table afterwards, the default categories included.
    if not Category.objects.exists():
        default_categories = import_module("karayalo.listings.migrations.0002_default_categories")
        default_categories.add_categories(apps, None)
    return Community.load()


@pytest.fixture
def make_person(db):
    def make(email="sara@example.com", name="Sara", approved=True, **fields):
        fields.setdefault("approved_at", timezone.now() if approved else None)
        person = User.objects.create_user(email, name, **fields)
        EmailAddress.objects.create(user=person, email=email, verified=True, primary=True)
        return person

    return make


@pytest.fixture
def emailed_code(db, mailoutbox):
    """Read the one-time code from the newest email."""

    def read():
        return re.search(r"^([A-Z0-9]{3,}-?[A-Z0-9]{3,})$", mailoutbox[-1].body, re.M).group(1)

    return read


@pytest.fixture
def confirm(client, emailed_code):
    """Sign in, then prove it again with a fresh code, as the page asks."""

    def confirm(person):
        client.force_login(person)
        client.post(reverse("account_request_reauthentication_code"), {"recipient": person.email})
        client.post(reverse("account_confirm_reauthentication_code"), {"code": emailed_code()})

    return confirm


@pytest.fixture
def make_item(community, make_person):
    def make(owner=None, category="tools", **changes):
        owner = owner or make_person(f"owner{Listing.objects.count()}@example.com", "Omar")
        kind, _new = Category.objects.get_or_create(slug=category, defaults={"name": category})
        item = services.create_draft(owner, kind, [photo()])
        details = {
            "title": "Cordless drill",
            "description": "Works well.",
            "condition": "good",
            "daily_price": 50000,
            "deposit": 200000,
            "replacement_value": 1000000,
            "area": "F-8",
            "latitude": CENTRE[0],
            "longitude": CENTRE[1],
        } | changes
        for name, value in details.items():
            setattr(item, name, value)
        item.save()
        services.publish(item)
        return item

    return make


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr("django.utils.timezone.now", lambda: clock.time)
    with timezone.override(KARACHI):
        yield clock


@pytest.fixture
def sara(make_person):
    return make_person()


@pytest.fixture
def item(make_item):
    return make_item()


@pytest.fixture
def ask(item, sara):
    def ask(first=3, last=5, borrower=None, listing=None):
        listing = listing or item
        return rental_services.request_rental(
            listing, borrower or sara, day(first), day(last), "Hello"
        )

    return ask


@pytest.fixture
def approved(ask, item):
    def approved(first=3, last=5, **options):
        rental = ask(first, last, **options)
        rental_services.approve(rental, rental.owner, "Cafe in F-8")
        return fresh(rental)

    return approved


@pytest.fixture
def lent(approved, clock):
    """The borrower has the item, and today is the first day."""

    def lent(first=3, last=5, **options):
        rental = approved(first, last, **options)
        clock.forward(days=first)
        hand_over(rental)
        return fresh(rental)

    return lent


@pytest.fixture
def moderator(make_person):
    person = make_person("mod@example.com", "Mona", is_staff=True)
    Authenticator.objects.create(user=person, type="totp", data={"secret": "x"})
    return person
