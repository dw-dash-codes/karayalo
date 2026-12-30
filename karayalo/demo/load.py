"""Builds the demo through the same rules as the pages, so each record could be a real one."""

from contextlib import contextmanager
from datetime import timedelta
from unittest import mock

from allauth.account.models import EmailAddress
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone

from karayalo.accounts.models import User
from karayalo.community.models import Community
from karayalo.community.money import to_minor
from karayalo.listings import services as listings
from karayalo.listings.models import Category
from karayalo.notifications.models import Job
from karayalo.rentals import services as rentals
from karayalo.rentals.models import ConditionRecord
from karayalo.trust import services as trust
from karayalo.trust.models import Report
from karayalo.trust.reviews import write_review

from .data import ITEMS, NOTICE, OPERATOR, PAST, PEOPLE
from .pictures import photos

HANDOVER, RETURN = ConditionRecord.Stage


def email_of(name):
    return f"{name.lower()}@example.org"


@contextmanager
def at(moment):
    """Run the rules as if it were another time, for rentals that are already over."""
    with mock.patch("django.utils.timezone.now", lambda: moment):
        yield


def make_person(name, joined):
    area, latitude, longitude, about = PEOPLE[name]
    person = User.objects.create_user(
        email_of(name),
        name,
        area=area,
        about=about,
        latitude=latitude,
        longitude=longitude,
        date_joined=joined,
        adult_confirmed_at=joined,
        approved_at=joined,
    )
    EmailAddress.objects.create(user=person, email=person.email, verified=True, primary=True)
    return person


def make_item(key, people):
    owner, category, title, condition, description, amounts, answers = ITEMS[key]
    currency = Community.load().currency
    price, deposit, cost = (to_minor(amount, currency) for amount in amounts)
    category = Category.objects.get(slug=category)
    item = listings.create_draft(people[owner], category, photos(key))
    item.title, item.condition, item.description = title, condition, description
    item.daily_price, item.deposit, item.replacement_value = price, deposit, cost
    item.save()
    for question in category.questions.all():
        if question.label in answers:
            item.answers.create(question=question, value=answers[question.label])
    listings.publish(item)
    return item


def condition_photo(key):
    return photos(key)[:1]


class Story:
    """One rental, told step by step."""

    def __init__(self, items, people, key, borrower, start, length, now):
        self.key, self.item, self.borrower = key, items[key], people[borrower]
        self.first = timezone.localdate(now) + timedelta(days=start)
        self.last = self.first + timedelta(days=length - 1)
        self.now = now

    def on(self, day, hours=0):
        """A moment on that day, but never in the future."""
        return min(rentals.start_of(day, 11) + timedelta(hours=hours), self.now)

    def ask(self, when, text):
        with at(when):
            self.rental = rentals.request_rental(
                self.item, self.borrower, self.first, self.last, text
            )
        return self

    def approve(self, when, place="The cafe next to the main market"):
        with at(when):
            rentals.approve(self.rental, self.rental.owner, place)
        return self

    def say(self, when, person, text):
        with at(when):
            rentals.send_message(self.rental, person, text)
        return self

    def hand_over(self, when, confirmed=True):
        with at(when):
            rentals.record_condition(
                self.rental, self.rental.owner, HANDOVER, condition_photo(self.key), settled=True
            )
            if confirmed:
                rentals.confirm_condition(self.rental, self.borrower, HANDOVER, settled=True)
        return self

    def bring_back(self, when):
        with at(when):
            rentals.record_condition(
                self.rental, self.borrower, RETURN, condition_photo(self.key), "All clean."
            )
            rentals.confirm_condition(self.rental, self.rental.owner, RETURN, settled=True)
        return self


def past_rentals(items, people, now):
    for key, borrower, ago, length, by_borrower, by_owner in PAST:
        story = Story(items, people, key, borrower, -ago, length, now)
        before = story.first - timedelta(days=2)
        story.ask(story.on(before), "Hello, is this free on these days?")
        story.approve(story.on(before, 2)).hand_over(story.on(story.first))
        story.bring_back(story.on(story.last, 7))
        for hours, author, words in (
            (8, story.borrower, by_borrower),
            (9, story.rental.owner, by_owner),
        ):
            if words:
                with at(story.on(story.last, hours)):
                    write_review(story.rental, author, *words)


def current_rentals(items, people, now):
    """One rental for each thing that can wait for someone."""

    def story(key, borrower, start, length):
        return Story(items, people, key, borrower, start, length, now)

    hour = timedelta(hours=1)
    ayesha, zara = people["Ayesha"], people["Zara"]

    dress = story("dress", "Zara", 6, 2)
    dress.ask(
        now - 3 * hour, "Hello Ayesha, my cousin is getting married. Could I try it on first?"
    )

    coming = story("projector", "Maria", 4, 2)
    coming.ask(now - 26 * hour, "We want to show a film in the garden.")
    coming.approve(now - 25 * hour)
    coming.say(now - 24 * hour, coming.rental.owner, "Do you have a screen, or a white wall?")
    coming.say(now - 23 * hour, coming.borrower, "A white wall. See you on the day.")

    story("suitcase", "Ayesha", 0, 5).ask(now - 30 * hour, "I travel this week.").approve(
        now - 29 * hour
    ).hand_over(now - 2 * hour, confirmed=False)

    out = story("tent", "Hamza", -1, 4)
    out.ask(now - 72 * hour, "Two nights near the lake.").approve(now - 70 * hour)
    out.hand_over(out.on(out.first))

    late = story("chairs", "Zara", -4, 3)
    late.ask(now - 150 * hour, "For a small birthday.").approve(now - 148 * hour)
    late.hand_over(late.on(late.first))

    wrong = story("grill", "Ayesha", -7, 2)
    wrong.ask(now - 220 * hour, "Could I have it for the weekend?").approve(now - 218 * hour)
    wrong.hand_over(wrong.on(wrong.first)).bring_back(wrong.on(wrong.last, 6))
    with at(now - 20 * hour):
        text = "One wheel is broken. It was fine at the handover, as the photos show."
        rentals.report_problem(wrong.rental, wrong.rental.owner, text)
    wrong.say(now - 19 * hour, ayesha, "It broke while I was packing it. I am happy to pay for it.")

    with at(now - 5 * hour):
        text = "The description says seat covers are included, but they are not."
        trust.report(zara, Report.Kind.LISTING, items["chairs"], Report.Reason.WRONG, text)


@transaction.atomic
def load():
    now = timezone.now()
    joined = now - timedelta(days=120)
    last_job = Job.objects.order_by("-pk").values_list("pk", flat=True).first() or 0
    call_command("create_operator", OPERATOR, name="Omar the operator", verbosity=0)
    people = {name: make_person(name, joined) for name in PEOPLE}
    items = {}
    for number, key in enumerate(ITEMS):
        with at(now - timedelta(days=100 - number)):
            items[key] = make_item(key, people)
    past_rentals(items, people, now)
    current_rentals(items, people, now)
    community = Community.load()
    if not community.notice:
        community.notice = NOTICE
        community.save()
    # Emails about things that happened in the past would only confuse.
    Job.objects.filter(pk__gt=last_job, run_at__lte=now).delete()
    return people
