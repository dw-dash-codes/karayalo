"""Requirements A1 to A6. Names refer to docs/SPEC.md, section 6."""

import pytest
from allauth.account.models import EmailAddress
from django.test import Client
from django.urls import reverse
from PIL import Image

from karayalo.accounts.models import User
from karayalo.community.models import Community
from karayalo.notifications.jobs import run_next_job
from tests.test_listings import photo

JOIN = "/accounts/signup/"
DETAILS = {"email": "Sara@Example.com", "display_name": "Sara", "area": "F-8", "is_adult": "on"}


def join(client, **changes):
    return client.post(JOIN, {**DETAILS, **changes})


def signed_in(client):
    return "_auth_user_id" in client.session


def test_a1_join_then_sign_in_with_emailed_codes(client, db, emailed_code, mailoutbox):
    assert join(client).status_code == 302
    assert not signed_in(client)
    client.post(reverse("account_confirm_login_code"), {"code": emailed_code()})
    assert signed_in(client)
    assert EmailAddress.objects.get().verified, "the code also confirms the address"

    client.post(reverse("account_logout"))
    assert not signed_in(client)

    client.post(reverse("account_request_login_code"), {"email": "sara@example.com"})
    assert "sign-in code" in mailoutbox[-1].subject
    client.post(reverse("account_confirm_login_code"), {"code": emailed_code()})
    assert signed_in(client)
    assert not User.objects.get().has_usable_password()


def test_a1_wrong_code_is_refused(client, make_person, mailoutbox):
    make_person()
    client.post(reverse("account_request_login_code"), {"email": "sara@example.com"})
    for _attempt in range(4):
        client.post(reverse("account_confirm_login_code"), {"code": "WRONG1"})
    assert not signed_in(client)


def test_a1_codes_cannot_be_requested_without_limit(client, make_person, mailoutbox):
    make_person()
    for _attempt in range(40):
        client.post(reverse("account_request_login_code"), {"email": "sara@example.com"})
    assert len(mailoutbox) < 40


def test_a1_unknown_address_looks_the_same(client, make_person):
    make_person()
    url = reverse("account_request_login_code")
    known = client.post(url, {"email": "sara@example.com"})
    client.session.flush()
    unknown = client.post(url, {"email": "nobody@example.com"})
    assert (known.status_code, known.url) == (unknown.status_code, unknown.url)


def test_a1_password_pages_do_not_exist(client, make_person):
    client.force_login(make_person())
    for page in ["set/", "change/", "reset/"]:
        assert client.get(f"/accounts/password/{page}").status_code == 404
    assert client.get("/accounts/login/").url == reverse("account_request_login_code")


def test_a2_unconfirmed_email_cannot_enter(client, db):
    join(client)
    assert not EmailAddress.objects.get().verified
    assert client.get(reverse("accounts:home")).status_code == 302


def test_a3_profile_hides_contact_details(client, make_person):
    person = make_person(area="F-8")
    page = client.get(person.get_absolute_url()).content.decode()
    assert "Sara" in page and "F-8" in page and "Email confirmed" in page
    assert "sara@example.com" not in page


def test_a3_profile_text_cannot_run_scripts(client, make_person):
    person = make_person(about="<script>alert(1)</script>")
    response = client.get(person.get_absolute_url())
    assert "<script>alert" not in response.content.decode()
    policy = response.headers["Content-Security-Policy"]
    assert "'unsafe-inline'" not in policy


@pytest.mark.parametrize("state", [{"approved": False}, {"is_active": False}])
def test_a3_hidden_people_have_no_public_page(client, make_person, state):
    assert client.get(make_person(**state).get_absolute_url()).status_code == 404


def test_a3_people_edit_only_their_own_profile(client, make_person):
    sara, omar = make_person(), make_person("omar@example.com", "Omar")
    client.force_login(sara)
    data = {"display_name": "Sara K", "area": "G-9", "about": "", "is_staff": "on", "id": omar.pk}
    client.post(reverse("accounts:edit_profile"), data)
    sara.refresh_from_db()
    omar.refresh_from_db()
    assert (sara.display_name, sara.is_staff) == ("Sara K", False)
    assert omar.display_name == "Omar"


def test_a4_must_confirm_age(client, db):
    response = join(client, is_adult="")
    assert "You must be 18 or older" in response.content.decode()
    assert not User.objects.exists()


def test_a4_confirmation_time_is_kept(client, db):
    join(client)
    assert User.objects.get().adult_confirmed_at


def test_a6_open_signup_approves_at_once(client, community):
    join(client)
    assert User.objects.get().is_approved


def test_a6_approval_mode_waits_for_a_moderator(client, community, emailed_code):
    community.signup_mode = Community.SignupMode.APPROVAL
    community.save()
    join(client)
    client.post(reverse("account_confirm_login_code"), {"code": emailed_code()})
    assert not User.objects.get().is_approved
    assert "needs to approve" in client.get(reverse("accounts:home")).content.decode()


@pytest.mark.parametrize(
    ("email", "allowed"),
    [
        ("sara@example.edu", True),
        ("sara@example.com", False),
        ("sara@evil-example.edu", False),
        ("sara@example.edu.evil.com", False),
    ],
)
def test_a6_domain_mode(client, community, email, allowed):
    community.signup_mode = Community.SignupMode.DOMAIN
    community.allowed_email_domains = "example.edu"
    community.save()
    join(client, email=email)
    assert User.objects.exists() == allowed


def test_t1_domain_badge_needs_a_confirmed_address(community, make_person):
    community.allowed_email_domains = "example.edu"
    community.domain_badge = "Example University member"
    community.save()
    person = make_person("sara@example.edu")
    assert "Example University member" in person.badges
    EmailAddress.objects.update(verified=False)
    assert person.badges == []


def test_one_account_per_address_whatever_the_case(client, make_person):
    make_person()
    join(client, email="SARA@example.com")
    assert User.objects.count() == 1


def test_changing_email_needs_a_code_from_the_new_address(
    client, make_person, emailed_code, confirm
):
    person = make_person()
    confirm(person)
    client.post(reverse("account_email"), {"action_add": "", "email": "new@example.com"})
    person.refresh_from_db()
    assert person.email == "sara@example.com"
    client.post(reverse("account_email_verification_sent"), {"code": emailed_code()})
    person.refresh_from_db()
    assert person.email == "new@example.com"


def test_signing_out_other_devices(client, make_person):
    person = make_person()
    phone = Client(headers={"user-agent": "Mozilla/5.0 (Linux; Android 14) Chrome/156.0"})
    for device in (client, phone):
        device.force_login(person)
        device.get(reverse("accounts:home"))
    page = client.get(reverse("usersessions_list")).content.decode()
    assert "Chrome on Android" in page
    client.post(reverse("usersessions_list"))
    assert phone.get(reverse("accounts:home")).status_code == 302
    assert client.get(reverse("accounts:home")).status_code == 200


def test_profile_photo_is_cleaned_and_replaced(
    client, make_person, settings, tmp_path, django_capture_on_commit_callbacks
):
    settings.MEDIA_ROOT = tmp_path
    person = make_person()
    client.force_login(person)
    url, data = reverse("accounts:edit_profile"), {"display_name": "Sara"}
    names = []
    for _n in range(2):
        with django_capture_on_commit_callbacks(execute=True):
            client.post(url, data | {"new_photo": photo()})
        person.refresh_from_db()
        names.append(person.photo.name)
    with person.photo.open() as file:
        assert Image.open(file).size == (320, 320)
    assert names[0] != names[1] and not (tmp_path / names[0]).exists()
    with django_capture_on_commit_callbacks(execute=True):
        client.post(url, data | {"remove_photo": "on"})
    person.refresh_from_db()
    assert not person.photo and not (tmp_path / names[1]).exists()


def test_new_device_sends_an_email(client, make_person, emailed_code, mailoutbox):
    make_person()

    def sign_in(device):
        device.post(reverse("account_request_login_code"), {"email": "sara@example.com"})
        device.post(reverse("account_confirm_login_code"), {"code": emailed_code()})
        assert signed_in(device)
        device.post(reverse("account_logout"))
        while run_next_job():
            pass

    sign_in(client)
    sign_in(client)
    assert not [m for m in mailoutbox if "New sign-in" in m.subject]
    sign_in(Client(headers={"user-agent": "Mozilla/5.0 (Windows NT 10.0) Firefox/150.0"}))
    alerts = [m for m in mailoutbox if "New sign-in" in m.subject]
    assert len(alerts) == 1 and "Firefox on Windows" in alerts[0].body
