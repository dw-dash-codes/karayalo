"""The demo has to work on the first try, because it is the first thing a contributor sees."""

import pytest
from django.core.management import CommandError, call_command
from django.urls import reverse

from karayalo.accounts.models import User
from karayalo.demo.data import ITEMS
from karayalo.demo.pictures import photos
from karayalo.listings.models import Listing
from karayalo.notifications.models import Job
from karayalo.rentals.models import Rental
from karayalo.trust.models import Review

from .helpers import photo, run_jobs


@pytest.fixture(autouse=True)
def small_photos(monkeypatch):
    """Saving every real photo takes about ten seconds."""
    monkeypatch.setattr("karayalo.demo.load.photos", lambda key: [photo(size=(80, 60))])


def test_every_item_has_its_photos():
    for key in ITEMS:
        assert len(photos(key)) == 2


@pytest.fixture
def demo(community, settings):
    settings.DEBUG = True
    call_command("load_demo", verbosity=0)


def test_demo_shows_every_part_of_the_software(demo, client, mailoutbox):
    state = Rental.State
    assert Listing.objects.public().count() == 12
    assert "not real offers" in client.get(reverse("home")).content.decode()
    assert set(Rental.objects.values_list("state", flat=True)) >= {
        state.REQUESTED,
        state.APPROVED,
        state.HANDED_OVER,
        state.RETURNED,
        state.DISPUTED,
    }
    assert any(rental.days_late for rental in Rental.objects.all())
    assert Review.objects.visible().count() >= 10

    # Nobody gets a pile of emails about the past.
    run_jobs()
    assert not Job.objects.filter(status="failed").exists()
    assert len(mailoutbox) == 0

    for person in User.objects.all():
        client.force_login(person)
        assert client.get(reverse("accounts:home")).status_code == 200
        for rental in Rental.objects.for_person(person):
            assert client.get(rental.get_absolute_url()).status_code == 200
    assert client.get(reverse("home")).status_code == 200


@pytest.mark.parametrize("hour", [0, 9, 23])
def test_demo_loads_at_any_time_of_day(community, settings, clock, hour):
    clock.time = clock.time.replace(hour=hour, minute=5)
    settings.DEBUG = True
    call_command("load_demo", verbosity=0)
    assert Rental.objects.count() == 12


def test_demo_loads_only_once_and_never_on_a_real_site(demo, settings):
    with pytest.raises(CommandError, match="already loaded"):
        call_command("load_demo")
    settings.DEBUG = False
    with pytest.raises(CommandError, match="only for development"):
        call_command("load_demo")
