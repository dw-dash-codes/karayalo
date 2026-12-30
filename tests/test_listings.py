"""Requirements L1 to L8, S1 to S4 and M2 photos. See docs/SPEC.md, section 6."""

import io
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.backends.postgresql.psycopg_any import DateRange
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from karayalo.community.money import format_money, to_minor
from karayalo.listings import services
from karayalo.listings.models import CalendarHold, Category, Listing, SavedSearch
from karayalo.listings.search import search
from karayalo.notifications.models import Job
from karayalo.rentals.models import Rental
from karayalo.rentals.services import request_rental

from .helpers import CENTRE, day, photo, run_jobs

DETAILS = {
    "title": "Black suit",
    "condition": "good",
    "description": "Two pieces.",
    "replacement_value": "25000",
    "daily_price": "1000",
    "deposit": "5000",
    "min_days": "1",
    "max_days": "7",
    "gap_days": "2",
    "area": "F-8",
    "latitude": "33.684421",
    "longitude": "73.047882",
}


def answers(item, **values):
    return {f"question_{q.pk}": values.get(q.label, "") for q in item.category.questions.all()}


def start_listing(client, category="event-clothing", photos=None):
    data = {"category": Category.objects.get(slug=category).pk, "photos": photos or [photo()]}
    return client.post(reverse("listings:new"), data)


# Listings


def test_l1_list_an_item_from_start_to_finish(client, community, make_person):
    client.force_login(make_person())
    response = start_listing(client, photos=[photo(), photo("b.png", "PNG")])
    item = Listing.objects.get()
    assert response.url == reverse("listings:details", args=[item.public_id])
    assert item.status == "draft" and item.photos.count() == 2

    data = DETAILS | answers(item, Size="M", **{"Made for": "Men"})
    response = client.post(response.url, data, follow=True)
    item.refresh_from_db()
    assert item.status == "active"
    assert (item.daily_price, item.deposit) == (100000, 500000)
    page = response.content.decode()
    assert "Black suit" in page and "Rs 1,000 a day" in page and "Made for" in page


@pytest.mark.parametrize("missing", ["title", "condition", "description", "area", "deposit"])
def test_l1_every_detail_is_needed(client, community, make_person, missing):
    client.force_login(make_person())
    url = start_listing(client).url
    item = Listing.objects.get()
    data = DETAILS | answers(item, Size="M", **{"Made for": "Men"}) | {missing: ""}
    assert client.post(url, data).status_code == 200
    item.refresh_from_db()
    assert item.status == "draft"


def test_l1_photos_are_limited_to_eight(client, community, make_person, make_item):
    client.force_login(make_person())
    start_listing(client, photos=[photo() for _n in range(9)])
    assert not Listing.objects.exists()
    item = make_item()
    services.add_photos(item, [photo() for _n in range(7)])
    with pytest.raises(services.ValidationError):
        services.add_photos(item, [photo()])
    assert item.photos.count() == 8


def test_l1_last_photo_of_a_listed_item_stays(client, make_item):
    item = make_item()
    client.force_login(item.owner)
    action = {"action": f"remove-{item.photos.get().pk}"}
    client.post(reverse("listings:photos", args=[item.public_id]), action)
    assert item.photos.count() == 1


def test_l2_free_items(client, make_item):
    page = client.get(make_item(daily_price=0).get_absolute_url()).content.decode()
    assert "Free to borrow" in page


def test_l3_deposit_cannot_exceed_replacement_value(client, community, make_person):
    client.force_login(make_person())
    url = start_listing(client).url
    data = DETAILS | answers(Listing.objects.get(), Size="M", **{"Made for": "Men"})
    page = client.post(url, data | {"deposit": "25001"}).content.decode()
    assert "cannot be more than the cost to replace it" in page
    assert Listing.objects.get().status == "draft"


def test_l4_category_questions(client, community, make_person):
    client.force_login(make_person())
    url = start_listing(client).url
    item = Listing.objects.get()
    client.post(url, DETAILS | answers(item, Size="Enormous", **{"Made for": "Men"}))
    client.post(url, DETAILS | answers(item, **{"Made for": "Men"}))
    item.refresh_from_db()
    assert item.status == "draft" and not item.answers.exists()


def test_l4_changing_category_pauses_until_questions_are_answered(make_item):
    item = make_item()
    services.change_category(item, Category.objects.get(slug="shoes"))
    assert item.status == "paused"
    with pytest.raises(services.ValidationError):
        services.publish(item)


@pytest.mark.parametrize(("first", "last", "free"), [(5, 6, False), (5, 7, True), (5, 10, False)])
def test_l5_rental_length(make_item, first, last, free):
    item = make_item(min_days=3, max_days=5)
    assert (services.why_unavailable(item, day(first), day(last)) is None) == free


def test_l5_cleaning_days_are_reserved_too(make_item):
    item = make_item(gap_days=2)
    CalendarHold.objects.create(
        listing=item, days=services.days_needed(item, day(10), day(12)), kind="rental"
    )
    assert services.why_unavailable(item, day(13), day(13))
    assert services.why_unavailable(item, day(15), day(16)) is None
    assert services.why_unavailable(item, day(8), day(8)), "its own cleaning would overlap"
    assert services.why_unavailable(item, day(7), day(7)) is None


def test_l6_block_and_unblock_dates(client, make_item):
    item = make_item()
    client.force_login(item.owner)
    url = reverse("listings:dates", args=[item.public_id])
    client.post(url, {"start": day(3), "end": day(5)})
    assert services.why_unavailable(item, day(5), day(5))
    assert services.why_unavailable(item, day(6), day(6)) is None
    page = client.post(url, {"start": day(5), "end": day(8)}).content.decode()
    assert "already blocked or rented" in page
    client.post(reverse("listings:unblock_dates", args=[item.public_id, item.holds.get().pk]))
    assert services.why_unavailable(item, day(5), day(5)) is None


def test_l6_owner_cannot_unblock_a_rental(client, make_item):
    item = make_item()
    hold = CalendarHold.objects.create(listing=item, days=DateRange(day(1), day(3)), kind="rental")
    client.force_login(item.owner)
    url = reverse("listings:unblock_dates", args=[item.public_id, hold.pk])
    assert client.post(url).status_code == 404


def test_l6_pause_hides_an_item(client, make_item, make_person):
    item = make_item()
    client.force_login(item.owner)
    client.post(reverse("listings:status", args=[item.public_id]), {"action": "pause"})
    assert client.get(item.get_absolute_url()).status_code == 200
    client.force_login(make_person())
    assert client.get(item.get_absolute_url()).status_code == 404
    assert not search({}, CENTRE).exists()


def test_l6_editing_can_keep_an_item_paused(client, make_item):
    item = make_item()
    services.pause(item)
    client.force_login(item.owner)
    url = reverse("listings:details", args=[item.public_id])
    client.post(url, DETAILS | {"keep_paused": "1"})
    item.refresh_from_db()
    assert (item.title, item.status) == ("Black suit", "paused")


def test_l6_delete_removes_photos_but_not_during_a_rental(
    client, make_item, make_person, django_capture_on_commit_callbacks
):
    item = make_item()
    files = [item.photos.get().image.name, item.photos.get().small.name]
    rental = request_rental(item, make_person(), day(1), day(2), "Hello")
    Rental.objects.update(state="approved")
    client.force_login(item.owner)
    url = reverse("listings:delete", args=[item.public_id])
    client.post(url)
    assert Listing.objects.exists()
    rental.delete()
    with django_capture_on_commit_callbacks(execute=True):
        client.post(url)
    assert not Listing.objects.exists()
    assert not any(default_storage.exists(name) for name in files)


def test_l8_banned_items_are_shown(client, community, make_person):
    client.force_login(make_person())
    page = client.get(reverse("listings:new")).content.decode()
    for words in ["Weapons", "Alcohol", "Live animals", "Helmets and child car seats"]:
        assert words in page


@pytest.mark.django_db(transaction=True)
def test_r2_overlapping_holds_cannot_both_be_saved(make_item):
    """Two requests at the same moment. The database must accept only one."""
    item = make_item()

    def hold(_n):
        try:
            services.block_dates(item, day(3), day(5))
            return True
        except services.ValidationError:
            return False
        finally:
            connection.close()

    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(hold, range(8))) == 1


# Who may do what


@pytest.mark.parametrize("page", ["details", "category", "photos", "dates", "delete"])
def test_only_the_owner_can_open_item_tools(client, make_item, make_person, page):
    item = make_item()
    url = reverse(f"listings:{page}", args=[item.public_id])
    assert client.get(url).status_code == 302
    client.force_login(make_person())
    assert client.get(url).status_code == 404
    assert client.post(url, {"start": day(1), "end": day(2)}).status_code == 404
    assert Listing.objects.exists() and not item.holds.exists()


def test_only_the_owner_can_change_status(client, make_item, make_person):
    item = make_item()
    client.force_login(make_person())
    url = reverse("listings:status", args=[item.public_id])
    assert client.post(url, {"action": "pause"}).status_code == 404


def test_a2_unapproved_people_cannot_list(client, community, make_person):
    client.force_login(make_person(approved=False))
    assert start_listing(client).status_code == 403
    assert not Listing.objects.exists()


@pytest.mark.parametrize("change", [{"is_active": False}, {"approved_at": None}])
def test_items_of_hidden_people_are_hidden(client, make_item, change):
    item = make_item()
    type(item.owner).objects.filter(pk=item.owner_id).update(**change)
    assert client.get(item.get_absolute_url()).status_code == 404
    assert not search({}, CENTRE).exists()


# Photos and place


def test_photos_lose_hidden_data_and_get_random_names(make_item):
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"
    exif.get_ifd(0x8825)[1] = "N"
    exif[0x0112] = 6  # The camera was held sideways.
    item = make_item()
    services.add_photos(item, [photo("my-home-address.jpg", exif=exif)])
    saved = item.photos.last()
    data = saved.image.read()
    assert b"SecretCamera" not in data and "address" not in saved.image.name
    picture = Image.open(io.BytesIO(data))
    assert picture.format == "WEBP" and not picture.getexif()
    assert picture.size == (600, 800), "turned upright"


@pytest.mark.parametrize(
    "upload",
    [
        SimpleUploadedFile("page.jpg", b"<html><script>alert(1)</script></html>"),
        SimpleUploadedFile("cut.jpg", photo().read()[:400]),
        SimpleUploadedFile("drawing.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
        photo("anim.gif", "GIF"),
    ],
    ids=["html", "damaged", "svg", "gif"],
)
def test_files_that_are_not_photos_are_refused(client, community, make_person, media, upload):
    client.force_login(make_person())
    page = start_listing(client, photos=[photo(), upload]).content.decode()
    assert "could not be read" in page
    assert not Listing.objects.exists()
    assert not [path for path in media.rglob("*") if path.is_file()]


def test_huge_pictures_are_refused(client, community, make_person, monkeypatch):
    monkeypatch.setattr("karayalo.images.MAX_PIXELS", 1000)
    client.force_login(make_person())
    assert "too many pixels" in start_listing(client).content.decode()


def test_place_is_rounded_before_saving(client, community, make_person):
    person = make_person()
    client.force_login(person)
    url = start_listing(client).url
    client.post(url, DETAILS | answers(Listing.objects.get(), Size="M", **{"Made for": "Men"}))
    item = Listing.objects.get()
    assert (item.latitude, item.longitude) == (Decimal("33.68"), Decimal("73.05"))
    person.refresh_from_db()
    assert person.latitude == Decimal("33.68"), "remembered for the next item"


def test_an_item_works_without_a_point(client, make_item):
    item = make_item(latitude=None, longitude=None)
    assert client.get("/items/?sort=nearest").status_code == 200
    assert list(search({}, CENTRE)) == [item]
    assert not search({"distance": 25}, CENTRE).exists()


# Search


@pytest.mark.parametrize("words", ["suit", "suits", "BLACK suit", "two-piece", "omar's suit", "m"])
def test_s1_words(make_item, words):
    item = make_item(title="Black two-piece suit", description="Omar's wedding suit")
    question = Category.objects.get(slug="event-clothing").questions.first()
    item.answers.create(question=question, value="M")
    make_item(title="Red cordless drill", description="For walls")
    assert list(search({"words": words}, CENTRE)) == [item]


def test_s1_filters(make_item):
    near = make_item(title="Near", daily_price=30000)
    far = make_item(title="Far", daily_price=90000, latitude=Decimal("33.80"))
    shoes = Category.objects.get(slug="shoes")
    Listing.objects.filter(pk=far.pk).update(category=shoes)
    assert list(search({"distance": 10}, CENTRE)) == [near]
    assert list(search({"max_price": 30000}, CENTRE)) == [near]
    assert list(search({"category": "shoes"}, CENTRE)) == [far]
    assert list(search({"sort": "nearest"}, CENTRE)) == [near, far]
    assert search({}, CENTRE).get(pk=far.pk).distance == pytest.approx(16.7, abs=0.1)


def test_s2_dates_agree_with_the_item_page(make_item):
    """Search and the item page use different code, so compare them on every date."""
    item = make_item(min_days=2, max_days=4, gap_days=1)
    services.block_dates(item, day(6), day(7))
    for first in range(-1, 12):
        for length in range(1, 6):
            dates = day(first), day(first + length - 1)
            found = search({"start": dates[0], "end": dates[1]}, CENTRE).exists()
            assert found == (services.why_unavailable(item, *dates) is None), dates


def test_s3_results_show_what_people_need(client, make_item):
    make_item()
    page = client.get("/items/").content.decode()
    for words in ["Cordless drill", "Rs 500 a day", "Rs 2,000 deposit", "under 1 km", "no reviews"]:
        assert words in page


def test_s4_empty_results_offer_wider_searches(client, make_item):
    make_item()
    page = client.get("/items/?words=tent&distance=5").content.decode()
    assert "Search at any distance" in page and "Sign in to save it" in page


def test_s4_saved_search_sends_one_email(client, make_item, make_person, mailoutbox):
    sara = make_person()
    client.force_login(sara)
    saved = reverse("listings:saved_searches")
    client.post(saved, {"words": "drill", "distance": "10", "max_price": "600"})
    client.post(saved, {"words": "cordless"})
    client.post(saved, {"words": "tent"})
    assert SavedSearch.objects.count() == 3
    item = make_item()
    run_jobs()
    services.pause(item)
    services.publish(item)
    run_jobs()
    assert [message.to for message in mailoutbox] == [["sara@example.com"]]
    assert item.get_absolute_url() in mailoutbox[0].body
    page = client.get(saved).content.decode()
    assert "Up to Rs 600 a day" in page and "max_price=600" in page


def test_s4_no_email_about_your_own_item(make_person, make_item, mailoutbox):
    sara = make_person()
    SavedSearch.objects.create(
        owner=sara, filters={"words": "drill"}, latitude=CENTRE[0], longitude=CENTRE[1]
    )
    make_item(owner=sara)
    run_jobs()
    assert not mailoutbox


def test_s4_people_delete_only_their_own_searches(client, make_person):
    saved = SavedSearch.objects.create(
        owner=make_person(), filters={"words": "x"}, latitude=CENTRE[0], longitude=CENTRE[1]
    )
    client.force_login(make_person("omar@example.com", "Omar"))
    client.post(reverse("listings:delete_saved_search", args=[saved.pk]))
    assert SavedSearch.objects.exists()


@pytest.mark.parametrize(
    "query",
    [
        "distance=abc&max_price=-1&sort=drop",
        "start=2026-02-31&end=x",
        "max_price=1e400",
        "max_price=NaN",
        "words=%00",
        "words='(&|!",
        "page=999&category=nope",
        "start=2027-01-05",
        "start=9999-12-31&end=9999-12-31",
    ],
)
def test_strange_searches_do_not_break_the_page(client, make_item, query):
    item = make_item()
    assert client.get(f"/items/?{query}").status_code == 200
    assert client.get(f"{item.get_absolute_url()}?{query}").status_code == 200


def test_search_point_stays_out_of_the_address(client, community):
    data = {"latitude": "33.72345", "longitude": "73.09", "next": "/items/?words=a"}
    response = client.post(reverse("listings:set_near"), data)
    assert response.url == "/items/?words=a"
    assert client.session["near"] == ["33.72", "73.09"]
    outside = client.post(reverse("listings:set_near"), data | {"next": "https://evil.example"})
    assert outside.url == "/items/"


def test_quote_shows_rent_deposit_and_total(client, make_item):
    item = make_item()
    page = client.get(item.get_absolute_url(), {"start": day(1), "end": day(3)}).content.decode()
    assert "Rent for 3 days" in page and "Rs 1,500" in page and "Rs 3,500" in page


# Money and jobs


@pytest.mark.parametrize(
    ("typed", "currency", "stored", "shown"),
    [
        ("1500", "PKR", 150000, "Rs 1,500"),
        ("1500.5", "EUR", 150050, "EUR 1,500.50"),
        ("1500", "JPY", 1500, "JPY 1,500"),
        ("1.5", "KWD", 1500, "KWD 1.500"),
    ],
)
def test_money(community, typed, currency, stored, shown):
    assert to_minor(typed, currency) == stored
    assert format_money(stored, currency) == shown


def test_failed_jobs_try_again_later(db, monkeypatch):
    def broken():
        raise RuntimeError("mail server is down")

    monkeypatch.setitem(services.enqueue.__globals__["_handlers"], "broken", broken)
    job = services.enqueue("broken")
    run_jobs()
    job.refresh_from_db()
    assert (job.status, job.attempts) == ("waiting", 1)
    assert job.run_at > timezone.now()
    Job.objects.update(attempts=4, run_at=timezone.now())
    run_jobs()
    job.refresh_from_db()
    assert job.status == "failed" and "mail server" in job.last_error


def test_every_category_has_a_photo(community):
    from django.contrib.staticfiles import finders

    new = Category(name="Musical instruments", slug="instruments")
    for category in [*Category.objects.all(), new]:
        assert finders.find(category.photo), category
