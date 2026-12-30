"""The main journeys, as people do them. The rules behind each step are tested elsewhere."""

import pytest
from django.urls import reverse
from django.utils import timezone

from karayalo.accounts.models import Block
from karayalo.community.models import Community
from karayalo.listings.models import Listing
from karayalo.rentals.models import Rental
from karayalo.trust.models import Review

from ..helpers import KARACHI, day, photo

PHOTO = {"name": "item.jpg", "mimeType": "image/jpeg", "buffer": photo().read()}


@pytest.fixture(autouse=True)
def local_days(community):
    with timezone.override(KARACHI):
        yield


def press(page, name):
    page.get_by_role("button", name=name, exact=True).click()


def follow(page, name):
    page.get_by_role("link", name=name, exact=True).first.click()


def see(page, text):
    page.get_by_text(text).first.wait_for()


def address(rental):
    return rental.get_absolute_url()


def test_join_and_list_an_item(open_browser, emailed_code, transactional_db):
    page = open_browser()
    page.goto("/")
    follow(page, "Join")
    page.get_by_label("Your name").fill("Sara")
    page.get_by_label("Email").fill("sara@example.com")
    page.get_by_label("I am 18 or older").check()
    press(page, "Create account")
    page.locator("input[name=code]").wait_for()
    page.locator("input[name=code]").fill(emailed_code())
    page.keyboard.press("Enter")

    follow(page, "Rent out")
    page.get_by_label("Category").select_option(label="Event clothing")
    page.get_by_label("Photos").set_input_files([PHOTO])
    press(page, "Continue")
    page.get_by_label("Title").fill("Black suit")
    page.get_by_label("Size").select_option("M")
    page.get_by_label("Made for").select_option("Men")
    page.get_by_label("Condition").select_option("good")
    page.get_by_label("Description").fill("Worn twice.")
    page.get_by_label("Cost to replace it").fill("20000")
    page.get_by_label("Price per day").fill("1000")
    see(page, "Example, 3 days:")
    assert page.get_by_label("Refundable deposit").input_value() == "4000"
    page.get_by_label("Area", exact=True).fill("G-11")
    press(page, "Save and list it")
    see(page, "Your item is listed.")

    visitor = open_browser()
    visitor.goto("/")
    visitor.get_by_label("Your price a day").fill("2000")
    see(visitor, "Rs 8,000")
    visitor.locator("#home-words").fill("suits")
    press(visitor, "Search")
    follow(visitor, "Black suit")
    see(visitor, "Worn twice.")
    assert Listing.objects.public().count() == 1


def ask_and_approve(sara, omar, item):
    sara.goto(item.get_absolute_url())
    today = day(0).isoformat()
    sara.get_by_label("First day").fill(today)
    sara.get_by_label("Last day").fill(day(1).isoformat())
    press(sara, "See the cost")
    follow(sara, "Ask to rent")
    sara.get_by_label("Message to the owner").fill("Could I collect it tonight?")
    press(sara, "Send request")
    see(sara, "Request sent.")
    rental = Rental.objects.get()
    omar.goto(address(rental))
    see(omar, "Could I collect it tonight?")
    follow(omar, "Approve")
    omar.get_by_label("Where to meet").fill("Cafe in F-8")
    press(omar, "Approve request")
    see(omar, "Approved. The days are reserved.")
    return rental


def hand_over(sara, omar, rental):
    omar.goto(address(rental))
    follow(omar, "Record handover")
    omar.get_by_label("Photos of the item now").set_input_files([PHOTO])
    omar.get_by_label("I received").check()
    press(omar, "Save record")
    see(omar, "Recorded. We asked the other person to confirm.")
    sara.goto(address(rental))
    see(sara, "Cafe in F-8")
    follow(sara, "Check and confirm")
    sara.get_by_label("I paid").check()
    press(sara, "Confirm")
    see(sara, "Confirmed.")


def test_a_full_rental_with_reviews(open_browser, item, sara):
    borrower, owner = open_browser(sara), open_browser(item.owner)
    rental = ask_and_approve(borrower, owner, item)
    hand_over(borrower, owner, rental)

    follow(borrower, "Record return")
    borrower.get_by_label("Photos of the item now").set_input_files([PHOTO])
    press(borrower, "Save record")
    see(borrower, "Recorded. We asked the other person to confirm.")
    owner.goto(address(rental))
    follow(owner, "Check and confirm")
    owner.get_by_label("I gave back the deposit").check()
    press(owner, "Confirm")
    see(owner, "This rental is finished")

    for page, name, words in ((owner, "Sara", "On time."), (borrower, "Omar", "Easy to meet.")):
        page.goto(address(rental))
        follow(page, f"Review {name}")
        page.get_by_label("5, excellent").check()
        page.locator("textarea").fill(words)
        press(page, "Save review")
        see(page, "Review saved. Thank you.")
    borrower.goto(item.owner.get_absolute_url())
    see(borrower, "Easy to meet.")
    rental.refresh_from_db()
    assert rental.state == Rental.State.RETURNED
    assert Review.objects.visible().count() == 2


def test_a_dispute(open_browser, item, sara, moderator):
    borrower, owner = open_browser(sara), open_browser(item.owner)
    rental = ask_and_approve(borrower, owner, item)
    hand_over(borrower, owner, rental)
    follow(borrower, "Report a problem")
    borrower.get_by_label("What went wrong?").fill("It does not switch on.")
    press(borrower, "Send report")
    see(borrower, "A moderator is looking at this")

    judge = open_browser(moderator)
    judge.goto(reverse("trust:moderation"))
    follow(judge, item.title)
    see(judge, "It does not switch on.")
    see(judge, "Could I collect it tonight?")
    judge.get_by_label("Record the outcome and close this").check()
    judge.get_by_label("Reason").fill("Broken before the handover. Return the deposit.")
    press(judge, "Save decision")
    see(judge, "Decision saved.")
    owner.goto(address(rental))
    see(owner, "Broken before the handover. Return the deposit.")


def test_blocking(open_browser, item, sara):
    page = open_browser(sara)
    page.goto(item.owner.get_absolute_url())
    see(page, item.title)
    follow(page, "Block")
    press(page, "Block Omar")
    see(page, "Blocked. They are not told.")
    page.goto(reverse("listings:results"))
    assert page.get_by_text(item.title).count() == 0
    assert Block.objects.filter(blocker=sara, blocked=item.owner).exists()

    owner = open_browser(item.owner)
    owner.goto(reverse("listings:results"))
    see(owner, item.title)
    assert Community.load().name in owner.title()
