"""Automated accessibility checks (WCAG 2.2 AA) and sideways scrolling, on every main page.

They find missing labels, weak contrast and small targets. They do not replace trying the pages
with a keyboard and a screen reader.
"""

import pytest
from axe_playwright_python.sync_playwright import Axe
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from karayalo.accounts.models import User
from karayalo.listings.models import Listing
from karayalo.rentals.models import Rental
from karayalo.trust.models import Report

from ..helpers import KARACHI, day, photo

RULES = {
    "runOnly": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"],
    "resultTypes": ["violations"],
}


@pytest.fixture
def demo(community, settings, monkeypatch):
    monkeypatch.setattr("karayalo.demo.load.photos", lambda key: [photo()])
    settings.DEBUG = True
    call_command("load_demo", verbosity=0)
    settings.DEBUG = False


def check(page, address):
    response = page.goto(address)
    assert response.status == 200, address
    problems = [
        f"{address}: {problem['id']}: {node['target']} {node['failureSummary']}"
        for problem in Axe().run(page, options=RULES).response["violations"]
        for node in problem["nodes"]
    ]
    wide = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    if wide > 0:
        problems.append(f"{address}: {wide}px wider than the phone")
    return problems


def person(name):
    return User.objects.get(display_name=name)


def rental(title, **filters):
    return Rental.objects.get(title__contains=title, **filters)


def visitor_pages():
    item = Listing.objects.get(title__contains="two-piece").get_absolute_url()
    return None, [
        reverse("home"),
        reverse("account_signup"),
        reverse("account_request_login_code"),
        reverse("listings:results"),
        reverse("listings:results") + "?words=nothing+like+this",
        item,
        person("Ayesha").get_absolute_url(),
    ]


def account_pages():
    names = "accounts:home accounts:edit_profile accounts:emails accounts:blocked account_email"
    names += " accounts:data usersessions_list listings:saved_searches"
    other = person("Ayesha")
    pages = [reverse(name) for name in names.split()]
    pages.append(reverse("accounts:block", args=[other.public_id]))
    pages.append(reverse("trust:report_person", args=[other.public_id]))
    return person("Zara"), pages


def lending_pages():
    item = Listing.objects.get(title__contains="suitcase")
    names = "detail details category photos dates delete"
    pages = [reverse(f"listings:{name}", args=[item.public_id]) for name in names.split()]
    return item.owner, [reverse("listings:my_items"), reverse("listings:new"), *pages]


def borrower_pages():
    zara = person("Zara")
    late = rental("chairs", borrower=zara)
    dates = f"?start={day(20)}&end={day(21)}"
    pages = [reverse(f"rentals:{name}", args=[late.public_id]) for name in ("return", "problem")]
    ask = reverse(
        "rentals:request", args=[Listing.objects.get(title__contains="two-piece").public_id]
    )
    waiting = rental("dress", borrower=zara)
    cancel = reverse("rentals:cancel", args=[waiting.public_id])
    return zara, [reverse("rentals:list"), late.get_absolute_url(), *pages, ask + dates, cancel]


def owner_pages():
    waiting = rental("dress")
    names = ("detail", "approve", "decline")
    pages = [reverse(f"rentals:{name}", args=[waiting.public_id]) for name in names]
    loan = rental("suitcase")
    pages.append(reverse("rentals:handover", args=[loan.public_id]))
    return waiting.owner, [reverse("rentals:list"), *pages]


def moderator_pages():
    dispute = Rental.objects.get(state=Rental.State.DISPUTED)
    report = Report.objects.get()
    return User.objects.get(is_staff=True), [
        reverse("trust:moderation"),
        reverse("rentals:moderate", args=[dispute.public_id]),
        reverse("trust:report_detail", args=[report.pk]),
        reverse("trust:person_detail", args=[report.person.public_id]),
    ]


@pytest.mark.parametrize(
    "pages",
    [
        visitor_pages,
        account_pages,
        lending_pages,
        borrower_pages,
        owner_pages,
        moderator_pages,
    ],
)
def test_pages_are_accessible(open_browser, demo, moderator, pages):
    # The demo's operator has no authenticator app, so the test's own moderator looks instead.
    User.objects.filter(is_superuser=True).update(is_staff=False)
    with timezone.override(KARACHI):
        who, addresses = pages()
        page = open_browser(who)
        problems = [problem for address in addresses for problem in check(page, address)]
    assert not problems, "\n".join(problems)
