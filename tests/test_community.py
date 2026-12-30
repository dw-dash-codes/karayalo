"""Requirement O1 and the public pages."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from karayalo.accounts.models import User
from karayalo.accounts.services import block
from karayalo.community.models import Community
from karayalo.listings.models import Category
from karayalo.trust.reviews import write_review

from .helpers import bring_back, fresh


def test_o1_only_one_community_can_exist(community):
    Community(name="Second").save()
    assert Community.objects.count() == 1


def test_o1_settings_appear_on_the_home_page(client, community):
    community.name = "Campus Share"
    community.area_name = "Example University"
    community.currency_label = "EUR"
    community.example_daily_price = 10
    community.save()
    page = client.get("/").content.decode()
    assert "Campus Share serves Example University" in page
    assert "EUR 10" in page and "EUR 40" in page
    assert 'min="1" max="50" step="1" value="10"' in page


def test_the_home_page_shows_only_real_reviews(client, community, lent, sara, clock, make_person):
    assert "What people say" not in client.get("/").content.decode()
    rental = lent()
    bring_back(rental)
    write_review(fresh(rental), sara, 5, "Easy to meet.")
    # Hidden until the owner has written one too.
    assert "Easy to meet." not in client.get("/").content.decode()
    write_review(fresh(rental), rental.owner, 2, "Came back dirty.")
    page = client.get("/").content.decode()
    assert "Easy to meet." in page and "Came back dirty." not in page
    client.force_login(make_person("nadia@example.com", "Nadia"))
    block(User.objects.get(email="nadia@example.com"), sara)
    assert "Easy to meet." not in client.get("/").content.decode()


@pytest.mark.parametrize(
    ("field", "value"),
    [("time_zone", "Mars/Base"), ("currency", "rs"), ("country", "Pakistan")],
)
def test_o1_bad_settings_are_refused(community, field, value):
    setattr(community, field, value)
    with pytest.raises(ValidationError):
        community.full_clean()


def test_o1_domain_mode_needs_a_domain(community):
    community.signup_mode = Community.SignupMode.DOMAIN
    with pytest.raises(ValidationError):
        community.full_clean()


def test_health_page(client, db):
    assert client.get("/health/").content == b"ok"


def test_o2_a_category_can_be_taken_out_of_use(client, community, make_person):
    category = Category.objects.get(slug="tools")
    category.is_active = False
    category.save()
    client.force_login(make_person())
    page = client.get(reverse("listings:new")).content.decode()
    assert "Event clothing" in page and ">Tools<" not in page


def test_o2_contact_and_legal_pages_are_linked(client, community):
    community.contact_email = "help@example.org"
    community.terms_url = "https://example.org/terms"
    community.privacy_url = "https://example.org/privacy"
    community.save()
    page = client.get("/").content.decode()
    for address in ("mailto:help@example.org", community.terms_url, community.privacy_url):
        assert f'href="{address}"' in page


def test_the_home_page_shows_the_closest_items_once_it_knows_the_place(
    client, community, make_item, sara
):
    make_item(title="Far tent", latitude="34.60", longitude="73.05")
    make_item(title="Close tent", latitude="33.66", longitude="73.05")
    make_item(title="Closest tent", latitude="33.65", longitude="73.05")
    make_item(title="Newest tent", latitude=None, longitude=None)

    page = client.get("/").content.decode()
    assert "Just listed" in page and "Close to you" not in page
    assert page.index("Newest tent") < page.index("Closest tent")

    here = {"latitude": "33.6512", "longitude": "73.0498", "next": "/"}
    assert client.post(reverse("listings:set_near"), here).url == "/"
    assert client.session["near"] == ["33.65", "73.05"]  # About one kilometre, never exact.
    page = client.get("/").content.decode()
    assert "Close to you" in page
    assert page.index("Closest tent") < page.index("Close tent")
    assert "Far tent" not in page and "Newest tent" not in page

    # Someone in another country sees the newest items, and is told why.
    client.post(reverse("listings:set_near"), here | {"latitude": "51.50", "longitude": "-0.12"})
    page = client.get("/").content.decode()
    assert "Nothing is listed near you yet" in page and "Newest tent" in page


def test_a_notice_is_shown_everywhere_until_it_is_cleared(client, community):
    pages = ["/", reverse("listings:results"), reverse("account_signup")]
    assert "noindex" not in client.get("/").content.decode()
    community.notice = "We are still testing."
    community.save()
    for address in pages:
        page = client.get(address).content.decode()
        assert "We are still testing." in page and 'name="robots" content="noindex"' in page
