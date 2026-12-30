"""Requirements T1 to T7, M1 and the exit test for milestone 4. See docs/SPEC.md."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from allauth.mfa.models import Authenticator
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from karayalo.accounts import services as account_services
from karayalo.accounts.models import User
from karayalo.listings import services as listing_services
from karayalo.listings.models import Listing
from karayalo.listings.search import search
from karayalo.rentals import services as rental_services
from karayalo.rentals.models import Message, Rental, RentalEvent
from karayalo.trust import services
from karayalo.trust.emails import TEXTS
from karayalo.trust.models import AuditEntry, Report, Review
from karayalo.trust.reviews import write_review

from .helpers import CENTRE, bring_back, day, fresh, photo, run_jobs, subjects, url

pytestmark = pytest.mark.usefixtures("clock")

State = Rental.State
Kind = Report.Kind
Action = AuditEntry.Action


@pytest.fixture
def finished(lent):
    def finished(**options):
        rental = lent(**options)
        bring_back(rental)
        return fresh(rental)

    return finished


@pytest.fixture
def operator(make_person):
    person = make_person("boss@example.com", "Bella", is_staff=True, is_superuser=True)
    Authenticator.objects.create(user=person, type="totp", data={"secret": "x"})
    return person


def again(person):
    return User.objects.get(pk=person.pk)


def page_of(client, person, address):
    client.force_login(person)
    return client.get(address).content.decode()


def report_url(page, thing):
    key = thing.public_id if hasattr(thing, "public_id") else thing.pk
    return reverse(f"trust:{page}", args=[key])


def decide(client, moderator, report, **data):
    client.force_login(moderator)
    return client.post(report_url("report_detail", report), {"reason": "Rule 3", **data})


def actions(person):
    return list(person.moderation_history.order_by("pk").values_list("action", flat=True))


# The exit test


def test_a_moderator_settles_a_dispute_and_suspends_someone(
    client, lent, sara, item, moderator, mailoutbox
):
    rental = lent()
    complaint = "The speaker came back broken"
    client.force_login(item.owner)
    client.post(url("problem", rental), {"text": complaint})
    client.force_login(moderator)
    assert rental.title in client.get(reverse("trust:moderation")).content.decode()
    page = client.get(url("moderate", rental)).content.decode()
    assert complaint in page and report_url("person_detail", sara) in page
    client.post(url("moderate", rental), {"action": "resolve", "note": "Photos show the damage"})
    assert fresh(rental).state == State.RESOLVED

    client.post(report_url("person_detail", sara), {"measure": "week", "reason": "Broke it"})
    entry = sara.moderation_history.get()
    assert (entry.action, entry.actor, entry.reason) == (Action.SUSPENDED, moderator, "Broke it")
    run_jobs()
    assert any("suspended until" in subject for subject in subjects(mailoutbox, sara))
    assert "Broke it" in mailoutbox[-1].body
    assert sara.display_name in client.get(reverse("trust:moderation")).content.decode()
    # Reviews open after a decision, but not for the suspended person.
    assert fresh(rental).can_review(item.owner) and not fresh(rental).can_review(again(sara))


# T2. Reviews


def test_t2_both_reviews_appear_together(client, finished, item, sara, mailoutbox):
    rental = finished()
    address = report_url("review", rental)
    client.force_login(sara)
    assert address in client.get(url("detail", rental)).content.decode()
    client.post(address, {"rating": 4, "text": "Clean and on time"})
    assert "Only you can see your review" in client.get(url("detail", rental)).content.decode()

    client.force_login(item.owner)
    for page in [url("detail", rental), item.owner.get_absolute_url()]:
        assert "Clean and on time" not in client.get(page).content.decode()
    client.post(address, {"rating": 5, "text": "Careful borrower"})
    assert "Clean and on time" in client.get(url("detail", rental)).content.decode()
    assert (
        "4.0 out of 5 from 1 review" in client.get(item.owner.get_absolute_url()).content.decode()
    )
    client.logout()
    assert "Careful borrower" in client.get(sara.get_absolute_url()).content.decode()
    assert "4.0 out of 5" in client.get(reverse("listings:results")).content.decode()
    run_jobs()
    for person in (sara, item.owner):
        told = [s for s in subjects(mailoutbox, person) if "reviewed your rental" in s]
        assert len(told) == 1


def test_t2_a_single_review_appears_after_14_days(client, finished, item, sara, clock, mailoutbox):
    rental = finished()
    write_review(rental, sara, 2, "Late to meet")
    clock.live(days=13)
    assert not Review.objects.visible().exists()
    clock.live(days=2)
    assert Review.objects.visible().count() == 1
    told = [s for s in subjects(mailoutbox, item.owner) if "reviewed your rental" in s]
    assert len(told) == 1
    # Nobody can answer a review after reading it.
    with pytest.raises(ValidationError):
        write_review(fresh(rental), item.owner, 1, "Revenge")
    client.force_login(item.owner)
    assert client.get(report_url("review", rental)).status_code == 302


def test_t2_people_are_asked_once_and_can_turn_it_off(finished, item, sara, clock, mailoutbox):
    User.objects.filter(pk=sara.pk).update(email_reviews=False)
    finished()
    clock.live(days=3)
    asked = [s for s in subjects(mailoutbox, item.owner) if s.startswith("How was")]
    assert len(asked) == 1
    assert not [s for s in subjects(mailoutbox, sara) if s.startswith("How was")]


@pytest.mark.parametrize("stage", ["requested", "approved", "lent", "cancelled"])
def test_t2_only_after_a_completed_rental(ask, approved, lent, sara, stage):
    if stage == "cancelled":
        rental = approved()
        rental_services.cancel(rental, sara, "Ill")
    else:
        rental = {"requested": ask, "approved": approved, "lent": lent}[stage]()
    with pytest.raises(ValidationError):
        write_review(fresh(rental), sara, 5)


def test_t2_strangers_and_second_reviews_are_refused(client, finished, sara, make_person):
    rental = finished()
    stranger = make_person("ali@example.com", "Ali")
    with pytest.raises(PermissionDenied):
        write_review(rental, stranger, 1)
    client.force_login(stranger)
    assert client.get(report_url("review", rental)).status_code == 404
    write_review(rental, sara, 5)
    with pytest.raises(ValidationError):
        write_review(rental, sara, 1)
    assert Review.objects.count() == 1


def test_t2_a_dispute_holds_reviews_back(finished, item, sara, moderator, clock):
    rental = finished()
    write_review(rental, sara, 1, "He kept the deposit")
    rental_services.report_problem(rental, sara, "No deposit")
    clock.live(days=20)
    assert not Review.objects.visible().exists()
    rental_services.moderate(rental, moderator, "resolve", "Deposit was paid")
    assert not Review.objects.visible().exists(), "the owner now has 14 days to write"
    write_review(fresh(rental), item.owner, 3)
    assert Review.objects.visible().count() == 2


@pytest.mark.parametrize("rating", ["0", "6", "", "x"])
def test_t2_ratings_go_from_one_to_five(client, finished, sara, rating):
    rental = finished()
    client.force_login(sara)
    assert client.post(report_url("review", rental), {"rating": rating}).status_code == 200
    assert not Review.objects.exists()


# T3. Reports


def test_t3_report_an_item_and_hide_it(client, item, sara, make_person, ask, moderator, mailoutbox):
    rental = ask(borrower=make_person("zed@example.com", "Zed"))
    client.force_login(sara)
    address = report_url("report_listing", item)
    assert address in client.get(item.get_absolute_url()).content.decode()
    client.post(address, {"reason": "scam", "text": "Stolen photos"})
    report = Report.objects.get()
    item.title = "Changed later"
    item.save()

    page = page_of(client, moderator, report_url("report_detail", report))
    assert "Cordless drill" in page and "Stolen photos" in page
    decide(client, moderator, report, hide_it="on")
    item.refresh_from_db()
    assert item.hidden_at and actions(item.owner) == [Action.HIDDEN]
    assert fresh(rental).state == State.DECLINED
    client.force_login(sara)
    assert client.get(item.get_absolute_url()).status_code == 404
    assert not search({}, CENTRE).exists()
    assert "Rule 3" in page_of(client, item.owner, item.get_absolute_url())
    with pytest.raises(ValidationError):
        listing_services.publish(item)

    run_jobs()
    assert "We looked at your report" in subjects(mailoutbox, sara)
    owner_mail = [m.body + m.subject for m in mailoutbox if m.to == [item.owner.email]]
    assert owner_mail and not any("Sara" in text for text in owner_mail)

    client.force_login(moderator)
    data = {"thing": f"listing-{item.pk}", "reason": "New photos"}
    client.post(report_url("show_again", item.owner), data)
    assert search({}, CENTRE).exists()


def test_t3_a_message_report_opens_the_conversation_and_logs_it(
    client, ask, item, sara, moderator, make_person
):
    rental = ask()
    rental_services.send_message(rental, item.owner, "You are an idiot")
    message = Message.objects.get(sender=item.owner)
    address = report_url("report_message", message)
    for person in (item.owner, make_person("ali@example.com", "Ali"), moderator):
        client.force_login(person)
        assert client.post(address, {"reason": "threat"}).status_code == 404
    client.force_login(sara)
    assert address in client.get(url("detail", rental)).content.decode()
    client.post(address, {"reason": "threat"})
    report = Report.objects.get()

    page = page_of(client, moderator, report_url("report_detail", report))
    assert "You are an idiot" in page and "Hello" in page
    assert actions(item.owner) == [Action.MESSAGES_READ]
    # The shared history must not tell the owner that someone reported them.
    assert not rental.events.filter(kind=RentalEvent.Kind.MESSAGES_READ).exists()
    decide(client, moderator, report, hide_it="on", measure="warn")
    for person in (sara, item.owner):
        page = page_of(client, person, url("detail", rental))
        assert "You are an idiot" not in page and "A moderator hid this message" in page


def test_t3_report_a_review_and_a_profile(client, finished, item, sara, moderator):
    rental = finished()
    write_review(rental, sara, 1, "Horrible words")
    write_review(rental, item.owner, 5)
    client.force_login(item.owner)
    review = Review.objects.get(author=sara)
    client.post(report_url("report_review", review), {"reason": "offensive"})
    decide(client, moderator, Report.objects.get(), hide_it="on")
    assert item.owner.rating["count"] == 0
    assert "Horrible words" not in page_of(client, item.owner, item.owner.get_absolute_url())

    User.objects.filter(pk=sara.pk).update(about="Call me on 0300", photo="people/x.webp")
    client.force_login(item.owner)
    client.post(report_url("report_person", sara), {"reason": "other", "text": "Phone number"})
    report = Report.objects.get(kind=Kind.PERSON)
    decide(client, moderator, report, hide_it="on", measure="warn")
    sara = again(sara)
    assert (sara.about, sara.photo.name) == ("", "") and "0300" in report.copy
    assert actions(sara)[-2:] == [Action.WARNED, Action.HIDDEN]


def test_t3_unpublished_reviews_cannot_be_reported(client, finished, item, sara):
    review = write_review(finished(), sara, 1)
    client.force_login(item.owner)
    assert client.get(report_url("report_review", review)).status_code == 404


def test_t3_dismissing_closes_every_report_about_the_same_thing(
    client, item, sara, make_person, moderator, mailoutbox
):
    ali = make_person("ali@example.com", "Ali")
    for person in (sara, ali):
        services.report(person, Kind.LISTING, item, "wrong")
    first = Report.objects.first()
    with pytest.raises(ValidationError):
        services.report(sara, Kind.LISTING, item, "wrong")
    decide(client, moderator, first)
    assert not Report.objects.filter(handled_at=None).exists()
    assert actions(item.owner) == [Action.DISMISSED]
    run_jobs()
    assert "We looked at your report" in subjects(mailoutbox, ali)
    assert not subjects(mailoutbox, item.owner), "nobody hears about a report without action"
    with pytest.raises(ValidationError):
        services.decide(first, moderator, "Again")


def test_t3_reports_need_a_reason_and_have_a_limit(client, item, sara, make_person):
    client.force_login(sara)
    address = report_url("report_listing", item)
    assert client.post(address, {"reason": "other", "text": ""}).status_code == 200
    assert not Report.objects.exists()
    for number in range(10):
        person = make_person(f"p{number}@example.com", "P")
        services.report(sara, Kind.PERSON, person, "scam")
    assert "limit of 10" in client.post(address, {"reason": "scam"}).content.decode()


def test_t3_the_reporter_is_told_when_no_moderator_can_look(client, item, sara, moderator):
    client.force_login(sara)
    page = client.post(
        report_url("report_person", moderator), {"reason": "scam"}, follow=True
    ).content.decode()
    assert "no other moderator" in page


# T4. Blocking


def test_t4_blocking_hides_both_ways_and_ends_requests(client, ask, item, sara, make_item):
    owner = item.owner
    saras = make_item(sara, title="Tent")
    rental = ask()
    theirs = ask(borrower=owner, listing=saras)
    client.force_login(sara)
    client.post(reverse("accounts:block", args=[owner.public_id]))
    assert fresh(rental).state == State.WITHDRAWN and fresh(theirs).state == State.DECLINED
    for person, hidden in ((sara, item), (owner, saras)):
        client.force_login(person)
        assert client.get(hidden.get_absolute_url()).status_code == 404
        assert hidden.title not in client.get(reverse("listings:results")).content.decode()
        assert hidden.title not in client.get(reverse("home")).content.decode()
        with pytest.raises(ValidationError):
            rental_services.request_rental(hidden, person, day(3), day(4), "Hi")
    # The blocked person cannot open the profile. The other one can, to unblock.
    client.force_login(owner)
    assert client.get(sara.get_absolute_url()).status_code == 404
    assert "Unblock" in page_of(client, sara, owner.get_absolute_url())
    client.post(reverse("accounts:unblock", args=[owner.public_id]))
    assert client.get(item.get_absolute_url()).status_code == 200


def test_t4_an_active_rental_stays_open_until_it_is_returned(client, lent, item, sara):
    rental = lent()
    account_services.block(sara, item.owner)
    rental_services.send_message(rental, item.owner, "When do you come?")
    assert rental.title in page_of(
        client, sara, reverse("accounts:block", args=[item.owner.public_id])
    )
    bring_back(rental)
    with pytest.raises(ValidationError):
        rental_services.send_message(rental, item.owner, "One more thing")
    assert "Send message" not in page_of(client, item.owner, url("detail", rental))
    write_review(fresh(rental), sara, 4)


def test_t4_no_emails_about_items_of_blocked_people(client, make_person, make_item, mailoutbox):
    sara, omar = make_person(), make_person("omar@example.com", "Omar")
    client.force_login(sara)
    client.post(reverse("listings:saved_searches"), {"words": "drill"})
    account_services.block(omar, sara)
    make_item(omar)
    run_jobs()
    assert not subjects(mailoutbox, sara)


def test_t4_people_only_unblock_for_themselves(client, sara, make_person):
    omar = make_person("omar@example.com", "Omar")
    account_services.block(sara, omar)
    client.force_login(omar)
    client.post(reverse("accounts:unblock", args=[sara.public_id]))
    assert sara.is_out_of_contact(omar)
    assert "Sara" not in client.get(reverse("accounts:blocked")).content.decode()
    with pytest.raises(ValidationError):
        account_services.block(sara, sara)


# T5 and T6. Suspensions


def test_t5_a_suspension_stops_new_things_but_not_a_return(
    client, ask, approved, item, sara, make_item, make_person, moderator, clock, mailoutbox
):
    ali = make_person("ali@example.com", "Ali")
    loan = approved(0, 2)
    rental_services.record_condition(loan, item.owner, "handover", [photo()], settled=True)
    rental_services.confirm_condition(loan, sara, "handover", settled=True)
    later = approved(10, 11)
    saras = make_item(sara, title="Tent")
    asked = ask(borrower=ali, listing=saras)
    services.act(sara, moderator, "month", "Threats")
    sara = again(sara)

    assert fresh(later).state == State.CANCELLED and fresh(later).hold is None
    assert rental_services.late_cancellations(sara) == 0
    assert rental_services.late_cancellations(item.owner) == 0
    assert fresh(asked).state == State.DECLINED
    client.force_login(ali)
    assert client.get(sara.get_absolute_url()).status_code == 404
    assert client.get(saras.get_absolute_url()).status_code == 404

    client.force_login(sara)
    for page in ["listings:new", "listings:my_items", "listings:saved_searches"]:
        assert client.get(reverse(page)).url == reverse("trust:suspended")
    for action in (
        lambda: rental_services.request_rental(item, sara, day(20), day(21), "Hi"),
        lambda: listing_services.publish(Listing.objects.get(pk=saras.pk)),
        lambda: services.report(sara, Kind.PERSON, ali, "scam"),
    ):
        with pytest.raises(ValidationError):
            action()
    assert "account is suspended" in page_of(client, item.owner, url("detail", loan))
    rental_services.send_message(loan, sara, "I will bring it tomorrow")
    bring_back(loan)
    assert fresh(loan).state == State.RETURNED

    clock.forward(days=31)
    assert again(sara).is_member
    client.force_login(ali)
    assert client.get(saras.get_absolute_url()).status_code == 200


def test_t6_reason_and_one_appeal(client, sara, moderator, clock, mailoutbox):
    client.force_login(sara)
    assert client.get(reverse("trust:suspended")).status_code == 302
    services.act(sara, moderator, "ban", "Fake photos")
    page = client.get(reverse("trust:suspended")).content.decode()
    assert "Fake photos" in page and "banned" in page and "Mona" not in page
    client.post(reverse("trust:suspended"), {"text": "They are mine"})
    client.post(reverse("trust:suspended"), {"text": "Please"})
    appeal = Report.objects.get()
    assert "They are mine" in page_of(client, moderator, report_url("report_detail", appeal))
    decide(client, moderator, appeal, decision="refuse")
    assert again(sara).is_suspended and actions(sara) == [Action.BANNED, Action.APPEAL_REFUSED]
    with pytest.raises(ValidationError):
        services.appeal(sara, "Once more")
    # A later suspension can be appealed again.
    clock.forward(hours=1)
    services.lift(sara, moderator, "Checked")
    services.act(sara, moderator, "week", "Again")
    decide(client, moderator, services.appeal(sara, "Sorry"), decision="accept")
    assert again(sara).is_member
    run_jobs()
    assert "Your account is open again" in subjects(mailoutbox, sara)


def test_t5_nobody_moderates_their_own_case(client, item, sara, moderator, operator):
    about = services.report(sara, Kind.PERSON, moderator, "scam")
    by = services.report(moderator, Kind.PERSON, sara, "scam")
    client.force_login(moderator)
    assert client.get(report_url("person_detail", moderator)).status_code == 404
    for report in (about, by):
        assert client.get(report_url("report_detail", report)).status_code == 404
        with pytest.raises(PermissionDenied):
            services.decide(report, moderator, "Fine")
    assert not services.open_reports(moderator).exists()
    assert services.open_reports(operator).count() == 2


def test_t5_who_can_suspend_staff(client, make_person, moderator, operator):
    other = make_person("mod2@example.com", "Max", is_staff=True)
    for person in (other, operator):
        with pytest.raises(PermissionDenied):
            services.act(person, moderator, "ban", "Coup")
        client.force_login(moderator)
        client.post(report_url("person_detail", person), {"measure": "ban", "reason": "Coup"})
        assert again(person).is_member
    services.act(moderator, operator, "week", "Abuse")
    client.force_login(moderator)
    assert client.get(reverse("trust:moderation")).status_code == 404
    assert client.get("/admin/").status_code == 302
    with pytest.raises(PermissionDenied):
        services.act(other, again(moderator), "warn", "Still here")


@pytest.mark.django_db(transaction=True)
def test_t5_a_request_cannot_slip_past_a_suspension(item, sara, moderator, clock):
    """Whichever comes first, no open request is left behind."""

    def in_thread(action):
        try:
            action()
        except ValidationError:
            pass
        finally:
            connection.close()

    jobs = [
        lambda: rental_services.request_rental(item, sara, day(3), day(4), "Hi"),
        lambda: services.act(sara, moderator, "week", "Spam"),
    ]
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(in_thread, jobs))
    assert again(sara).is_suspended
    assert not Rental.objects.filter(state=State.REQUESTED).exists()


def test_t5_a_suspended_owner_cannot_approve(ask, item, moderator):
    """Covers a request that arrived in the same moment as the suspension."""
    rental = ask()
    User.objects.filter(pk=item.owner.pk).update(suspended_at=timezone.now())
    with pytest.raises(ValidationError):
        rental_services.approve(fresh(rental), again(item.owner), "Cafe")
    assert fresh(rental).state == State.REQUESTED


PAGES = ["moderation", "report_detail", "person_detail", "show_again"]


@pytest.mark.parametrize("page", PAGES)
def test_t5_moderator_pages_are_closed_to_others(client, item, sara, make_person, page):
    report = services.report(sara, Kind.LISTING, item, "scam")
    args = {"report_detail": [report.pk], "moderation": []}.get(page, [sara.public_id])
    address = reverse(f"trust:{page}", args=args)
    method = client.post if page == "show_again" else client.get
    assert method(address).url.startswith(reverse("account_login"))
    client.force_login(sara)
    assert method(address).status_code == 404
    client.force_login(make_person("new@example.com", "Nina", is_staff=True))
    assert method(address).url == reverse("mfa_activate_totp")


def test_t5_every_kind_of_action_can_be_emailed(sara, moderator, mailoutbox):
    for action in TEXTS:
        entry = services.record(action, moderator, sara, "Why", target="Item: Drill")
        services.tell(entry)
    run_jobs()
    sent = [m for m in mailoutbox if m.to == [sara.email]]
    assert len(sent) == len(TEXTS)
    assert all("Why" in m.body and "%(" not in m.body + m.subject for m in sent)
    assert not any("Mona" in m.body for m in sent)


def test_t5_the_audit_log_is_read_only_and_ends(client, sara, moderator, operator, clock):
    services.act(sara, moderator, "warn", "Language")
    entry = AuditEntry.objects.get()
    client.force_login(operator)
    assert "Language" in client.get("/admin/trust/auditentry/").content.decode()
    assert client.post(f"/admin/trust/auditentry/{entry.pk}/delete/").status_code == 403
    clock.forward(days=729)
    run_jobs()
    assert AuditEntry.objects.exists()
    clock.forward(days=2)
    run_jobs()
    assert not AuditEntry.objects.exists()


# T7. Limits for new accounts


def test_t7_new_accounts_can_send_five_requests_a_day(make_item, make_person, clock, community):
    new = make_person("new@example.com", "New", date_joined=timezone.now())
    items = [make_item() for _number in range(7)]
    for item in items[:5]:
        rental_services.request_rental(item, new, day(3), day(4), "Hi")
    with pytest.raises(ValidationError, match="limit of 5"):
        rental_services.request_rental(items[5], new, day(3), day(4), "Hi")
    # Withdrawing does not give the request back.
    rental_services.withdraw(new.rentals_as_borrower.first(), new)
    with pytest.raises(ValidationError):
        rental_services.request_rental(items[5], new, day(3), day(4), "Hi")
    clock.forward(hours=25)
    rental_services.request_rental(items[5], new, day(3), day(4), "Hi")


def test_t7_listing_limit_and_older_accounts(make_item, make_person, community):
    community.new_account_listings = 2
    community.save()
    new = make_person("new@example.com", "New", date_joined=timezone.now())
    first, _second = make_item(new), make_item(new)
    with pytest.raises(ValidationError, match="limit of 2"):
        make_item(new)
    listing_services.pause(first)
    listing_services.publish(first)
    User.objects.filter(pk=new.pk).update(date_joined=timezone.now() - timedelta(days=15))
    assert make_item(again(new)).status == "active"


@pytest.mark.django_db(transaction=True)
def test_t7_the_limit_holds_for_requests_at_the_same_moment(make_item, make_person, community):
    community.new_account_requests = 2
    community.save()
    new = make_person("new@example.com", "New", date_joined=timezone.now())
    items = [make_item() for _number in range(5)]

    def ask(item):
        try:
            rental_services.request_rental(item, new, day(3), day(4), "Hi")
        except ValidationError:
            pass
        finally:
            connection.close()

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(ask, items))
    assert Rental.objects.count() == 2
