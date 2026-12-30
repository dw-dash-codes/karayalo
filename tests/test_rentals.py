"""Requirements R1 to R10, M1 to M3 and section 7. See docs/SPEC.md."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection
from django.urls import reverse

from karayalo.listings import services as listing_services
from karayalo.listings.search import search
from karayalo.notifications.models import Job
from karayalo.rentals import services
from karayalo.rentals.emails import TEXTS, send_rental_email
from karayalo.rentals.models import ConditionPhoto, ConditionRecord, Rental

from .helpers import (
    CENTRE,
    HANDOVER,
    RETURN,
    bring_back,
    day,
    fresh,
    hand_over,
    photo,
    run_jobs,
    subjects,
    url,
)

pytestmark = pytest.mark.usefixtures("clock")


# The whole journey


def test_two_people_complete_a_rental(client, item, sara, clock, mailoutbox):
    """The exit test for milestone 3, through the real pages."""
    dates = f"?start={day(3)}&end={day(5)}"
    client.force_login(sara)
    page = client.get(item.get_absolute_url() + dates).content.decode()
    ask_url = reverse("rentals:request", args=[item.public_id]) + dates
    assert ask_url.replace("&", "&amp;") in page
    page = client.get(ask_url).content.decode()
    assert "Rs 3,500" in page and "cannot get the money back" in page
    rental_url = client.post(ask_url, {"text": "For a shelf on Saturday"}).url
    rental = Rental.objects.get()
    assert rental_url == rental.get_absolute_url()

    client.force_login(item.owner)
    page = client.get(url("approve", rental)).content.decode()
    assert "Lend to Sara?" in page and "Email confirmed" in page
    client.post(url("approve", rental), {"meeting_place": "Cafe in F-8"})
    client.post(rental_url, {"text": "See you at 10"})

    clock.live(3)
    data = {"photos": [photo(), photo()], "notes": "Small scratch", "settled": "on"}
    assert client.post(url("handover", rental), data).url == rental_url
    client.force_login(sara)
    page = client.get(url("handover", rental)).content.decode()
    assert "Small scratch" in page and "I paid Rs 3,500" in page
    client.post(url("handover", rental), {"settled": "on"})
    assert fresh(rental).state == "handed_over"

    clock.live(2)
    client.post(url("return", rental), {"photos": [photo()]})
    client.force_login(item.owner)
    page = client.get(url("return", rental)).content.decode()
    assert "At the handover" in page and "I gave back the deposit of Rs 2,000" in page
    client.post(url("return", rental), {"settled": "on"})
    run_jobs()

    rental = fresh(rental)
    assert rental.state == "returned" and rental.return_record.confirmer_settled
    page = client.get(sara.get_absolute_url()).content.decode()
    assert "1 finished rental." in page
    assert subjects(mailoutbox, sara) == [
        "Omar approved your request for Cordless drill",
        "New message from Omar about Cordless drill",
        "Get ready for Cordless drill",
        "Confirm the handover of Cordless drill",
        "Cordless drill is due back soon",
        "The rental of Cordless drill is finished",
    ]
    assert subjects(mailoutbox, item.owner) == [
        "Sara wants to rent your Cordless drill",
        "Get ready for Cordless drill",
        "Sara confirmed the handover of Cordless drill",
        "Confirm the return of Cordless drill",
    ]
    assert not Job.objects.exclude(last_error="").exists()


# States


SPEC = {
    ("requested", "approved"),
    ("requested", "declined"),
    ("requested", "withdrawn"),
    ("requested", "expired"),
    ("approved", "cancelled"),
    ("approved", "handed_over"),
    ("handed_over", "returned"),
    ("handed_over", "disputed"),
    ("returned", "disputed"),
    ("disputed", "resolved"),
}


def test_section_7_every_state_change(ask):
    """Every pair of states: the ones in the specification work, and no others do."""
    rental = ask()
    for before in Rental.State:
        for after in Rental.State:
            rental.state = before
            try:
                services.change(rental, after)
                worked = True
            except ValidationError:
                worked = False
            assert worked == ((before, after) in SPEC), (before, after)


# Requests


def test_r1_a_request_does_not_reserve(ask, item):
    ask()
    assert listing_services.why_unavailable(item, day(3), day(5)) is None


def test_r1_requests_that_are_refused(ask, item, sara, make_person):
    ask(3, 5)
    for first, last, borrower in [
        (5, 6, sara),  # asked already
        (3, 5, item.owner),  # their own item
        (-1, 1, make_person("z@example.com")),  # in the past
        (3, 40, make_person("y@example.com")),  # too long
    ]:
        with pytest.raises(ValidationError):
            ask(first, last, borrower)
    ask(6, 7)
    listing_services.pause(item)
    with pytest.raises(ValidationError):
        ask(9, 9)
    assert Rental.objects.count() == 2


def test_a2_only_approved_members_can_ask(client, item, make_person):
    address = reverse("rentals:request", args=[item.public_id]) + f"?start={day(1)}&end={day(1)}"
    assert "login" in client.post(address, {"text": "Hi"}).url
    client.force_login(make_person(approved=False))
    assert client.post(address, {"text": "Hi"}).status_code == 403
    assert not Rental.objects.exists()


@pytest.mark.parametrize("query", ["", "?start=x&end=y", "?start=2027-03-20&end=2027-03-11"])
def test_request_page_without_good_dates(client, item, sara, query):
    client.force_login(sara)
    address = reverse("rentals:request", args=[item.public_id]) + query
    assert client.get(address).url == item.get_absolute_url()


def test_r2_approval_reserves_and_declines_the_rest(
    ask, item, make_person, mailoutbox, clock, sara
):
    item.gap_days = 2
    item.save()
    winner = ask(5, 6)
    cleaning = ask(8, 9, make_person("b@example.com", "Bilal"))
    before = ask(3, 3, make_person("c@example.com", "Chand"))
    free = ask(9, 9, make_person("d@example.com", "Dua"))
    services.approve(winner, item.owner, "Cafe")
    assert [fresh(r).state for r in (winner, cleaning, before, free)] == [
        "approved",
        "declined",
        "declined",
        "requested",
    ]
    assert listing_services.why_unavailable(item, day(8), day(8))
    assert not search({"start": day(5), "end": day(5)}, CENTRE).exists()
    run_jobs()
    declined = next(m for m in mailoutbox if m.to == ["b@example.com"])
    assert "rented to someone else" in declined.body


def test_r2_blocked_days_cannot_be_approved(ask, item):
    rental = ask(3, 5)
    listing_services.block_dates(item, day(5), day(5))
    with pytest.raises(ValidationError, match="already blocked"):
        services.approve(rental, item.owner, "Cafe")
    assert fresh(rental).state == "requested"


@pytest.mark.django_db(transaction=True)
def test_r2_two_approvals_at_the_same_moment(ask, item, make_person):
    rentals = [ask(3, 5 + n, make_person(f"p{n}@example.com", f"P{n}")) for n in range(6)]

    def approve(rental):
        try:
            services.approve(rental, rental.owner, "Cafe")
            return True
        except ValidationError:
            return False
        finally:
            connection.close()

    with ThreadPoolExecutor(6) as pool:
        assert sum(pool.map(approve, rentals)) == 1
    assert Rental.objects.filter(state="approved").count() == item.holds.count() == 1
    assert Rental.objects.filter(state="declined").count() == 5


@pytest.mark.parametrize(
    ("first", "hours"), [(5, 48), (1, 36), (0, 12)], ids=["later", "tomorrow", "today"]
)
def test_r3_requests_expire(ask, clock, mailoutbox, item, sara, first, hours):
    rental = ask(first, first)
    clock.forward(hours=hours, minutes=-1)
    run_jobs()
    assert fresh(rental).state == "requested"
    clock.forward(minutes=1)
    with pytest.raises(ValidationError):
        services.approve(rental, item.owner, "Cafe")
    run_jobs()
    assert fresh(rental).state == "expired"
    assert "No answer about Cordless drill" in subjects(mailoutbox, sara)


def test_r4_later_edits_do_not_change_a_rental(client, ask, item, sara):
    rental = ask()
    item.daily_price, item.deposit, item.title = 1, 2, "Other"
    item.save()
    client.force_login(sara)
    page = client.get(rental.get_absolute_url()).content.decode()
    assert "Cordless drill" in page and "Rs 1,500" in page and "Rs 2,000" in page


def test_decline_withdraw_and_reason(client, ask, item, sara, mailoutbox):
    declined, withdrawn = ask(3, 3), ask(4, 4)
    client.force_login(item.owner)
    client.post(url("decline", declined), {"reason": "It is broken"})
    client.force_login(sara)
    client.post(url("cancel", withdrawn))
    assert fresh(declined).state == "declined" and fresh(withdrawn).state == "withdrawn"
    assert "It is broken" in client.get(declined.get_absolute_url()).content.decode()
    run_jobs()
    assert "It is broken" in next(m for m in mailoutbox if "declined" in m.subject).body


def test_l6_deleting_an_item_answers_its_requests(client, ask, item, sara):
    rental = ask()
    listing_services.delete_listing(item)
    rental = fresh(rental)
    assert rental.state == "declined" and rental.listing is None
    client.force_login(sara)
    assert client.get(rental.get_absolute_url()).status_code == 200
    assert client.get(reverse("rentals:list")).status_code == 200


# Handover and return


def test_r5_photos_and_money_are_required(client, approved, clock):
    rental = approved(1, 2)
    clock.forward(days=1)
    client.force_login(rental.owner)
    page = client.post(url("handover", rental), {"settled": "on"}).content.decode()
    assert "Choose at least one photo" in page
    page = client.post(url("handover", rental), {"photos": [photo()]}).content.decode()
    assert "Settle the money first" in page
    with pytest.raises(ValidationError):
        services.record_condition(rental, rental.owner, HANDOVER, [photo()])
    assert not ConditionRecord.objects.exists() and not ConditionPhoto.objects.exists()


def test_r5_the_same_person_cannot_confirm(approved, clock, make_person):
    rental = approved(1, 2)
    clock.forward(days=1)
    services.record_condition(rental, rental.owner, HANDOVER, [photo()], settled=True)
    for person in (rental.owner, make_person("x@example.com")):
        with pytest.raises(PermissionDenied):
            services.confirm_condition(rental, person, HANDOVER, settled=True)
    with pytest.raises(ValidationError):
        services.record_condition(rental, rental.borrower, HANDOVER, [photo()], settled=True)
    assert fresh(rental).state == "approved"


def test_handover_cannot_be_recorded_days_early(client, approved, clock):
    rental = approved(3, 4)
    client.force_login(rental.owner)
    assert "Record handover" not in client.get(rental.get_absolute_url()).content.decode()
    with pytest.raises(ValidationError, match="day before"):
        services.record_condition(rental, rental.owner, HANDOVER, [photo()], settled=True)
    clock.forward(days=2)
    hand_over(rental)


def test_owner_can_record_the_return(lent):
    rental = lent()
    services.record_condition(rental, rental.owner, RETURN, [photo()], settled=True)
    with pytest.raises(ValidationError):
        services.confirm_condition(rental, rental.borrower, RETURN)
    services.confirm_condition(rental, rental.borrower, RETURN, settled=True)
    assert fresh(rental).state == "returned"


def test_free_items_ask_nothing_about_money(client, make_item, sara, clock):
    item = make_item(daily_price=0, deposit=0)
    rental = services.request_rental(item, sara, day(0), day(0), "Hi")
    services.approve(rental, item.owner, "Cafe")
    client.force_login(item.owner)
    assert "I received" not in client.get(url("handover", rental)).content.decode()
    client.post(url("handover", rental), {"photos": [photo()]})
    client.force_login(sara)
    client.post(url("handover", rental))
    assert fresh(rental).state == "handed_over"


def test_a_record_made_by_mistake_can_be_removed(client, approved, clock, media):
    rental = approved(1, 2)
    clock.forward(days=1)
    client.force_login(rental.owner)
    client.post(url("handover", rental), {"photos": [photo()], "settled": "on"})
    assert "Remove record" in client.get(url("handover", rental)).content.decode()
    client.post(url("handover", rental))
    assert not ConditionRecord.objects.exists()
    assert rental.events.filter(kind="record_removed").exists()


def test_an_early_return_frees_the_remaining_days(lent, item):
    item.gap_days = 1
    item.save()
    rental = lent(3, 10)
    bring_back(rental)
    assert listing_services.why_unavailable(item, day(1), day(1)), "cleaning"
    assert listing_services.why_unavailable(item, day(2), day(2)) is None


def test_r6_unconfirmed_steps(client, lent, clock, mailoutbox, moderator):
    rental = lent(1, 2)
    clock.forward(days=1)
    services.record_condition(rental, rental.borrower, RETURN, [photo()])
    clock.live(1)
    reminder = "Sara is waiting for you to confirm: Cordless drill"
    assert subjects(mailoutbox, rental.owner)[-1] == reminder
    client.force_login(rental.borrower)
    assert "Confirmed by one person only" in client.get(rental.get_absolute_url()).content.decode()
    clock.live(5)
    assert fresh(rental).state == "handed_over" and not fresh(rental).attention
    assert not [s for s in subjects(mailoutbox, rental.borrower) if "Please return" in s]
    clock.live(1)
    assert fresh(rental).attention == "unconfirmed"
    assert subjects(mailoutbox, moderator) == ["A rental needs a moderator: Cordless drill"]

    client.force_login(moderator)
    assert "Cordless drill" in client.get(reverse("trust:moderation")).content.decode()
    page = client.get(url("moderate", rental)).content.decode()
    assert "Private. You can read it only" in page and "Hello" not in page
    client.post(url("moderate", rental), {"action": "complete", "note": "Photos are clear"})
    rental = fresh(rental)
    assert rental.state == "returned" and not rental.attention
    assert rental.return_record.confirmed_by is None, "nobody confirms for someone else"


def test_r7_overdue(lent, clock, mailoutbox, moderator, item):
    rental = lent(1, 2)
    clock.live(12)
    late = [s for s in subjects(mailoutbox, rental.borrower) if s.startswith("Please return")]
    owner = [s for s in subjects(mailoutbox, rental.owner) if s.endswith("is overdue")]
    assert len(late) == len(owner) == 7
    assert len(subjects(mailoutbox, moderator)) == 1
    assert fresh(rental).attention == "overdue"
    assert listing_services.why_unavailable(item, day(0), day(0)), "still not free after a week"
    bring_back(rental)
    assert listing_services.why_unavailable(item, day(1), day(1)) is None
    assert not fresh(rental).attention


def test_r7_day_two_tells_a_moderator(lent, clock, moderator):
    rental = lent(1, 1)
    clock.live(1)
    assert fresh(rental).days_late == 1 and not fresh(rental).attention
    clock.forward(days=1)
    clock.live(1)
    assert fresh(rental).attention == "overdue", "also when the jobs did not run on day two"
    services.moderate(rental, moderator, "dismiss", "They are in touch")
    clock.live(2)
    assert not fresh(rental).attention


def test_r8_cancel(client, approved, item, sara, clock):
    early, late = approved(3, 3), approved(5, 5)
    client.force_login(sara)
    assert "Choose" not in client.post(url("cancel", early), {}).content.decode()
    assert fresh(early).state == "approved", "a reason is required"
    client.post(url("cancel", early), {"reason": "Plans changed"})
    assert fresh(early).state == "cancelled" and not fresh(early).cancelled_late
    assert listing_services.why_unavailable(item, day(3), day(3)) is None
    clock.forward(days=4)
    assert "late cancellation" in client.get(url("cancel", late)).content.decode()
    client.post(url("cancel", late), {"reason": "Ill"})
    assert fresh(late).cancelled_late
    assert "Cancelled late" not in client.get(sara.get_absolute_url()).content.decode()
    services.cancel(approved(1, 1), sara, "Ill again")
    page = client.get(sara.get_absolute_url()).content.decode()
    assert "Cancelled late 2 times" in page
    clock.forward(days=366)
    assert services.late_cancellations(sara) == 0


def test_r8_no_cancelling_after_the_handover_is_recorded(approved, clock):
    """Otherwise a borrower could take the item and cancel instead of confirming."""
    rental = approved(1, 2)
    clock.forward(days=1)
    services.record_condition(rental, rental.owner, HANDOVER, [photo()], settled=True)
    with pytest.raises(ValidationError, match="already recorded"):
        services.cancel(rental, rental.borrower, "Changed my mind")


def test_r9_no_handover(client, approved, clock, mailoutbox, item, sara):
    rental = approved(1, 3)
    clock.live(2)
    assert not [m for m in mailoutbox if "happen?" in m.subject]
    clock.live(1)
    assert len([m for m in mailoutbox if "happen?" in m.subject]) == 2
    client.force_login(sara)
    assert "Did you meet?" in client.get(rental.get_absolute_url()).content.decode()
    client.post(url("cancel", rental), {"reason": "Nobody came"})
    rental = fresh(rental)
    assert rental.closing_reason == "The rental did not take place. Nobody came"
    assert not rental.cancelled_late and not item.holds.exists()


def test_r10_the_next_borrower_is_warned(client, approved, lent, make_person, clock, mailoutbox):
    dua = make_person("dua@example.com", "Dua")
    following = approved(4, 5, borrower=dua)
    much_later = approved(12, 12, borrower=dua)
    rental = lent(1, 2)
    clock.live(2)
    assert fresh(following).item_is_late and not fresh(much_later).item_is_late
    assert "Cordless drill may not be ready for you" in subjects(mailoutbox, dua)
    assert "Cordless drill may not be back for the next rental" in subjects(
        mailoutbox, rental.owner
    )
    assert not services.is_late_to_cancel(fresh(following))
    bring_back(rental)
    run_jobs()
    assert not fresh(following).item_is_late
    assert "Cordless drill is back" in subjects(mailoutbox, dua)


def test_r10_cancelling_because_the_item_is_late_does_not_count(approved, lent, make_person, clock):
    dua = make_person("dua@example.com", "Dua")
    following = approved(3, 5, borrower=dua)
    lent(1, 2)
    clock.live(2)
    services.cancel(following, dua, "It is not back")
    assert not fresh(following).cancelled_late


# Problems and moderators


def test_dispute_from_report_to_outcome(client, lent, moderator, mailoutbox):
    rental = lent()
    client.force_login(rental.borrower)
    client.post(url("problem", rental), {"text": "It does not turn on"})
    assert fresh(rental).state == "disputed"
    run_jobs()
    assert "Sara reported a problem with Cordless drill" in subjects(mailoutbox, rental.owner)
    client.force_login(moderator)
    page = client.get(url("moderate", rental)).content.decode()
    assert "It does not turn on" in page and "Hello" in page
    assert rental.events.filter(kind="messages_read", actor=moderator).count() == 1
    client.post(url("moderate", rental), {"action": "resolve", "note": "Owner repairs it"})
    rental = fresh(rental)
    assert rental.state == "resolved" and rental.closing_reason == "Owner repairs it"
    client.force_login(rental.owner)
    page = client.get(rental.get_absolute_url()).content.decode()
    assert "Owner repairs it" in page
    assert "a moderator" in page and "Mona" not in page, "moderators are not named"


def test_problem_within_seven_days_of_return(client, lent, clock):
    rental = lent()
    bring_back(rental)
    clock.forward(days=7)
    with pytest.raises(ValidationError):
        services.report_problem(rental, rental.owner, "Damaged")
    clock.forward(minutes=-1)
    services.report_problem(rental, rental.owner, "Damaged")
    assert fresh(rental).state == "disputed"


def test_a_false_handover_goes_to_a_moderator(approved, clock, moderator):
    rental = approved(1, 2)
    clock.forward(days=1)
    with pytest.raises(ValidationError):
        services.report_problem(rental, rental.borrower, "Too early")
    services.record_condition(rental, rental.owner, HANDOVER, [photo()], settled=True)
    services.report_problem(rental, rental.borrower, "I never got it")
    assert fresh(rental).state == "approved"
    with pytest.raises(ValidationError, match="has to stay"):
        services.take_back_record(rental, rental.owner, HANDOVER)
    services.moderate(rental, moderator, "cancel", "Not handed over")
    rental = fresh(rental)
    assert rental.state == "cancelled" and rental.hold is None and rental.cancelled_by is None


def test_moderators_cannot_judge_their_own_rental(client, lent, moderator, make_item):
    rental = lent(borrower=moderator)
    services.report_problem(rental, rental.owner, "Damaged")
    client.force_login(moderator)
    assert client.get(url("moderate", rental)).status_code == 404
    with pytest.raises(PermissionDenied):
        services.moderate(rental, moderator, "resolve", "I am right")


def test_moderation_needs_staff_and_two_factor(client, lent, sara, make_person):
    rental = lent()
    services.report_problem(rental, rental.owner, "Damaged")
    pages = [reverse("trust:moderation"), url("moderate", rental)]
    client.force_login(sara)
    assert [client.get(page).status_code for page in pages] == [404, 404]
    client.force_login(make_person("s@example.com", "Staff", is_staff=True))
    for page in pages:
        assert client.get(page).url == reverse("mfa_activate_totp")
    assert client.get(photo_url(rental)).status_code == 404


def photo_url(rental):
    picture = ConditionPhoto.objects.filter(record__rental=rental).first()
    return reverse("rentals:photo", args=[rental.public_id, picture.pk])


# Who may see and do what


PAGES = ["detail", "approve", "decline", "cancel", "handover", "return", "problem"]


@pytest.mark.parametrize("page", PAGES)
def test_strangers_see_nothing(client, ask, make_person, moderator, page):
    rental = ask()
    assert "login" in client.get(url(page, rental)).url
    for stranger in (make_person("x@example.com", "X"), moderator):
        client.force_login(stranger)
        assert client.get(url(page, rental)).status_code == 404
        assert client.post(url(page, rental), {"text": "Hi", "reason": "x"}).status_code == 404
    assert fresh(rental).state == "requested" and rental.messages.count() == 1


def test_condition_photos_are_private(client, lent, make_person, moderator):
    rental = lent()
    address = photo_url(rental)
    assert client.get(address).status_code == 302
    for person, status in [
        (rental.owner, 200),
        (rental.borrower, 200),
        (make_person("x@example.com", "X"), 404),
        (moderator, 404),
    ]:
        client.force_login(person)
        response = client.get(address)
        assert response.status_code == status
        if status == 200:
            assert response["Content-Type"] == "image/webp"
            assert "private" in response["Cache-Control"]
            assert response.getvalue()
    services.report_problem(rental, rental.owner, "Damaged")
    response = client.get(address)
    assert response.status_code == 200 and response.getvalue()
    picture = ConditionPhoto.objects.first()
    assert "private" in picture.image.path


def test_photo_address_cannot_mix_rentals(client, lent, ask, sara, make_item):
    lent_rental = lent()
    omar = make_item(title="Tent").owner
    mine = ask(6, 6, omar)
    picture = ConditionPhoto.objects.filter(record__rental=lent_rental).first()
    client.force_login(omar)
    address = reverse("rentals:photo", args=[mine.public_id, picture.pk])
    assert client.get(address).status_code == 404


def test_people_cannot_act_for_the_other_side(ask, approved, sara):
    rental = ask(8, 9)
    with pytest.raises(PermissionDenied):
        services.approve(rental, sara, "Cafe")
    with pytest.raises(PermissionDenied):
        services.decline(rental, sara)
    with pytest.raises(PermissionDenied):
        services.withdraw(rental, rental.owner)


def test_meeting_place_is_private_until_approval(client, ask, item, sara):
    rental = ask()
    client.force_login(sara)
    assert "Where to meet" not in client.get(rental.get_absolute_url()).content.decode()
    services.approve(rental, item.owner, "Cafe in F-8")
    assert "Cafe in F-8" in client.get(rental.get_absolute_url()).content.decode()
    client.logout()
    assert "Cafe in F-8" not in client.get(item.get_absolute_url()).content.decode()


# Messages and emails


def test_m1_conversation(client, ask, item, sara, clock, mailoutbox):
    rental = ask()
    client.force_login(sara)
    client.post(rental.get_absolute_url(), {"text": "<script>alert(1)</script>"})
    page = client.get(rental.get_absolute_url()).content.decode()
    assert "&lt;script&gt;" in page and "<script>alert" not in page
    assert "Meet in a public place" in page, "M3"
    client.post(rental.get_absolute_url(), {"text": "  "})
    assert rental.messages.count() == 2
    services.withdraw(rental, sara)
    client.post(rental.get_absolute_url(), {"text": "One more"})
    assert rental.messages.count() == 2


def test_m2_one_email_until_the_person_looks(client, ask, item, sara, clock, mailoutbox):
    rental = ask()
    client.force_login(item.owner)
    client.get(rental.get_absolute_url())
    for _n in range(3):
        clock.forward(minutes=1)
        services.send_message(rental, sara, "Hello?")
    assert "New message" in client.get(reverse("rentals:list")).content.decode()
    run_jobs()
    news = "New message from Sara about Cordless drill"
    assert subjects(mailoutbox, item.owner).count(news) == 1
    client.get(rental.get_absolute_url())
    assert "New message" not in client.get(reverse("rentals:list")).content.decode()
    clock.forward(minutes=1)
    services.send_message(rental, sara, "Still there?")
    run_jobs()
    assert subjects(mailoutbox, item.owner).count(news) == 2


def test_m2_people_choose_their_emails(client, ask, item, sara, mailoutbox):
    client.force_login(sara)
    client.post(reverse("accounts:emails"), {})
    rental = ask()
    services.send_message(rental, item.owner, "Hello")
    services.approve(rental, item.owner, "Cafe")
    run_jobs()
    assert subjects(mailoutbox, sara) == ["Omar approved your request for Cordless drill"]


@pytest.mark.parametrize("about", TEXTS)
def test_m2_every_email_can_be_written(ask, item, moderator, mailoutbox, about):
    rental = ask()
    person = moderator if about == "moderator" else item.owner
    send_rental_email(rental, person.pk, about)
    message = mailoutbox[0]
    assert "%(" not in message.subject + message.body
    assert str(rental.public_id) in message.body and "Cordless drill" in message.body


def test_rental_list_puts_your_turn_first(client, ask, approved, item, sara):
    ask(8, 9)
    approved(3, 4)
    client.force_login(item.owner)
    page = client.get(reverse("rentals:list")).content.decode()
    assert page.index("Waiting for you") < page.index("Approve or decline")
    client.force_login(sara)
    page = client.get(reverse("rentals:list")).content.decode()
    assert "Waiting for Omar to answer" in page and "In progress" in page


# Keeping data


def test_old_photos_messages_and_requests_are_deleted(
    lent, ask, clock, media, django_capture_on_commit_callbacks
):
    declined = ask(1, 1)
    services.decline(declined, declined.owner)
    rental = lent()
    bring_back(rental)
    run_jobs()
    file = Path(ConditionPhoto.objects.first().image.path)
    assert file.exists()
    clock.forward(days=89)
    run_jobs()
    assert ConditionPhoto.objects.count() == 2
    clock.forward(days=1)
    with django_capture_on_commit_callbacks(execute=True):
        run_jobs()
    assert not ConditionPhoto.objects.exists() and rental.records.count() == 2
    assert not file.exists()
    clock.forward(days=100)
    run_jobs()
    assert not Rental.objects.filter(pk=declined.pk).exists() and rental.messages.exists()
    clock.forward(days=180)
    run_jobs()
    assert not rental.messages.exists() and fresh(rental).state == "returned"


def test_photos_stay_while_a_dispute_is_open(lent, clock, moderator):
    rental = lent()
    bring_back(rental)
    services.report_problem(rental, rental.owner, "Damaged")
    clock.forward(days=100)
    run_jobs()
    assert ConditionPhoto.objects.count() == 2
    services.moderate(rental, moderator, "resolve", "Agreed")
    clock.forward(days=89)
    run_jobs()
    assert ConditionPhoto.objects.count() == 2
    clock.forward(days=1)
    run_jobs()
    assert not ConditionPhoto.objects.exists()


def test_m3_the_conversation_shows_how_to_stay_safe(client, ask, sara):
    rental = ask()
    client.force_login(sara)
    page = client.get(url("detail", rental)).content.decode()
    assert "Meet in a public place, check the item, and pay only at the handover." in page
