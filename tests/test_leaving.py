"""Requirement A5: downloading your data and deleting your account. See docs/SPEC.md."""

import io
import json
import zipfile

import pytest
from allauth.account.models import EmailAddress
from allauth.usersessions.models import UserSession
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from karayalo.accounts import services
from karayalo.accounts.models import BlockedAddress, User
from karayalo.listings.models import Listing
from karayalo.rentals import services as rental_services
from karayalo.rentals.models import ConditionPhoto, Message, Rental
from karayalo.trust import services as trust
from karayalo.trust.models import Review
from karayalo.trust.reviews import write_review

from .helpers import bring_back, day, fresh, run_jobs, subjects, url

pytestmark = pytest.mark.usefixtures("clock")

DATA, DELETE = "accounts:data", "accounts:delete"


def again(person):
    return User.objects.get(pk=person.pk)


def download(client):
    response = client.post(reverse(DATA))
    archive = zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content)))
    return response, archive, archive.read("your-data.json").decode()


@pytest.mark.parametrize("page", [DATA, DELETE])
def test_a5_both_pages_ask_for_a_fresh_code(client, sara, page):
    assert client.get(reverse(page)).url.startswith(reverse("account_login"))
    client.force_login(sara)
    for method in (client.get, client.post):
        response = method(reverse(page))
        assert response.status_code == 302 and "reauthenticate" in response.url
    assert again(sara).deletion_requested_at is None


def test_a5_download(client, confirm, lent, item, sara, make_item, moderator):
    rental = lent()
    rental_services.send_message(rental, sara, "From Sara")
    rental_services.send_message(rental, item.owner, "From Omar")
    bring_back(rental)
    make_item(sara, title="Sara's tent")
    write_review(fresh(rental), item.owner, 1, "Secret until published")
    trust.report(item.owner, "person", sara, "scam", "Omar reported her")
    trust.act(sara, moderator, "warn", "Be polite")
    confirm(sara)
    response, archive, text = download(client)
    assert "attachment" in response["Content-Disposition"]
    assert "no-store" in response["Cache-Control"]
    data = json.loads(text)
    assert data["account"]["email"] == "sara@example.com"
    for shown in ["From Sara", "Sara's tent", "Be polite", "Cordless drill"]:
        assert shown in text
    for hidden in ["From Omar", "Secret until published", "Omar reported her", "Mona", "omar@"]:
        assert hidden not in text
    assert item.owner.email not in text and "Cafe in F-8" not in text
    folders = {name.partition("/")[0] for name in archive.namelist()}
    assert folders == {"your-data.json", "items", "handovers-and-returns"}
    # Only the photos she took herself: one item photo and one return photo.
    assert len(archive.namelist()) == 3


def test_a5_delete_after_seven_days(
    client,
    confirm,
    lent,
    ask,
    item,
    sara,
    make_item,
    clock,
    mailoutbox,
    media,
    django_capture_on_commit_callbacks,
):
    rental = lent()
    rental_services.send_message(rental, sara, "My number is 0300")
    bring_back(rental)
    write_review(fresh(rental), sara, 5, "Great drill")
    write_review(fresh(rental), item.owner, 4, "Sara was careful")
    saras = make_item(sara, title="Tent")
    clock.live(days=8)
    open_request = ask(20, 21)
    services.block(sara, item.owner)
    services.unblock(sara, item.owner)

    confirm(sara)
    page = client.get(reverse(DELETE)).content.decode()
    assert "after 7 days" in page and "Former member" in page
    client.post(reverse(DELETE))
    assert fresh(open_request).state == Rental.State.WITHDRAWN
    assert "Keep my account" in client.get(reverse("accounts:home")).content.decode()
    assert client.get(reverse("listings:new")).status_code == 403
    client.logout()
    assert client.get(sara.get_absolute_url()).status_code == 404
    assert client.get(saras.get_absolute_url()).status_code == 404
    client.force_login(sara)

    clock.live(days=6)
    assert again(sara).is_active
    with django_capture_on_commit_callbacks(execute=True):
        clock.live(days=2)
    gone = again(sara)
    assert gone.deleted_at and not gone.is_active and not gone.is_member
    assert (gone.display_name, gone.area, gone.about) == ("Former member", "", "")
    assert "sara" not in gone.email
    assert not EmailAddress.objects.filter(user=gone).exists()
    assert not UserSession.objects.filter(user=gone).exists()
    assert client.get(reverse("accounts:home")).status_code == 302, "signed out everywhere"
    assert not Listing.objects.filter(owner=gone).exists()
    assert len(list((media / "public" / "listings").iterdir())) == 2, "only Omar's photo is left"
    assert not Message.objects.filter(sender=gone).exists()
    assert not Review.objects.filter(subject=gone).exists()
    assert ConditionPhoto.objects.exists(), "evidence stays for 90 days"

    client.force_login(item.owner)
    for page in [url("detail", rental), item.owner.get_absolute_url(), reverse("rentals:list")]:
        page = client.get(page).content.decode()
        assert "Former member" in page and "Sara" not in page and "0300" not in page
    assert "Great drill" in client.get(item.owner.get_absolute_url()).content.decode()
    told = [m.subject for m in mailoutbox if m.to == ["sara@example.com"]]
    assert "We will delete your account in 7 days" in told
    assert told[-1] == "Your Karaya Lo account is deleted"
    # An ordinary member may come back with the same address.
    assert not BlockedAddress.objects.exists()


def test_a5_changing_your_mind(client, confirm, sara, make_item, clock):
    item = make_item(sara)
    confirm(sara)
    client.post(reverse(DELETE))
    clock.live(days=3)
    client.post(reverse("accounts:keep"))
    assert client.get(item.get_absolute_url()).status_code == 200
    # Asking again starts a new seven days. The first job must not end it early.
    services.request_deletion(again(sara))
    clock.live(days=5)
    assert again(sara).is_active
    clock.live(days=3)
    assert again(sara).deleted_at


def test_a5_deletion_waits_for_rentals_and_problems(lent, sara, item, clock):
    rental = lent(3, 14)
    services.request_deletion(sara)
    clock.live(days=9)
    assert again(sara).is_active
    bring_back(rental)
    clock.live(days=6)
    assert again(sara).is_active, "the owner can still report a problem"
    rental_services.report_problem(fresh(rental), item.owner, "Scratched")
    clock.live(days=5)
    assert again(sara).is_active


def test_a5_deletion_waits_for_reports_but_not_for_ever(sara, item, clock):
    trust.report(item.owner, "person", sara, "scam")
    services.request_deletion(sara)
    clock.live(days=29)
    assert again(sara).is_active
    clock.live(days=2)
    assert again(sara).deleted_at


@pytest.mark.parametrize(("measure", "days"), [("month", 30), ("ban", None)])
def test_t5_deleting_does_not_undo_a_suspension(
    client, sara, moderator, clock, community, measure, days
):
    trust.act(sara, moderator, measure, "Scam")
    services.request_deletion(again(sara))
    clock.live(days=8)
    assert again(sara).deleted_at
    blocked = BlockedAddress.objects.get()
    assert "sara" not in blocked.digest
    details = {"email": "Sara@Example.com", "display_name": "Sara", "is_adult": "on"}
    page = client.post(reverse("account_signup"), details).content.decode()
    assert "cannot be used here" in page
    clock.forward(days=30)
    client.post(reverse("account_signup"), details)
    assert User.objects.filter(email="sara@example.com").exists() == (days is not None)


def test_a5_moderators_give_up_their_role_first(client, confirm, moderator):
    with pytest.raises(ValidationError):
        services.request_deletion(moderator)
    User.objects.filter(pk=moderator.pk).update(is_staff=False)
    services.request_deletion(again(moderator))
    assert again(moderator).deletion_requested_at


def test_a5_a_later_role_also_stops_deletion(sara, clock):
    services.request_deletion(sara)
    User.objects.filter(pk=sara.pk).update(is_staff=True)
    clock.live(days=9)
    assert again(sara).is_active


def test_a5_leaving_people_cannot_ask_or_list(sara, item):
    services.request_deletion(sara)
    with pytest.raises(ValidationError):
        rental_services.request_rental(item, sara, day(3), day(4), "Hi")
    assert timezone.now() and subjects([], sara) == []


def test_a5_running_the_job_twice_changes_nothing(sara, clock):
    services.request_deletion(sara)
    clock.forward(days=8)
    run_jobs()
    first = again(sara).deleted_at
    assert services.delete_when_ready(sara.pk) is None
    assert again(sara).deleted_at == first
