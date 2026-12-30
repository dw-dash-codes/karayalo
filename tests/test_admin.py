"""Section 11: moderators and operators must use two-factor sign-in."""

import pytest
from allauth.mfa.models import Authenticator
from allauth.mfa.recovery_codes.internal.auth import RecoveryCodes
from allauth.mfa.totp.internal.auth import (
    TOTP,
    format_hotp_value,
    generate_totp_secret,
    hotp_value,
    yield_hotp_counters_from_time,
)
from django.core.management import call_command
from django.urls import reverse

from karayalo.accounts.models import User


@pytest.fixture
def operator(db):
    call_command("create_operator", "Boss@Example.com")
    return User.objects.get()


def test_visitors_are_sent_to_the_normal_sign_in(client, db):
    response = client.get("/admin/", follow=True)
    assert response.redirect_chain[-1][0].startswith(reverse("account_request_login_code"))
    assert "next=" in response.redirect_chain[-1][0]


def test_ordinary_people_are_refused(client, make_person):
    client.force_login(make_person())
    assert client.get("/admin/", follow=True).status_code == 403


def test_operator_without_second_factor_must_set_it_up(client, operator):
    client.force_login(operator)
    assert client.get("/admin/community/community/").status_code == 302
    assert client.get("/admin/login/").url == reverse("mfa_activate_totp")


def test_operator_signs_in_with_two_factors(client, operator, emailed_code):
    secret = generate_totp_secret()
    TOTP.activate(operator, secret)
    client.post(reverse("account_request_login_code"), {"email": operator.email})
    client.post(reverse("account_confirm_login_code"), {"code": emailed_code()})
    assert "_auth_user_id" not in client.session, "the emailed code alone must not be enough"

    counter = next(iter(yield_hotp_counters_from_time()))
    code = format_hotp_value(hotp_value(secret, counter))
    client.post(reverse("mfa_authenticate"), {"code": code})
    assert client.get("/admin/").status_code == 200
    page = client.get("/admin/community/community/", follow=True)
    assert page.status_code == 200 and b"Who can join" in page.content


def test_staff_cannot_promote_themselves(client, make_person):
    from django.contrib.auth.models import Permission

    person = make_person(is_staff=True)
    person.user_permissions.set(
        Permission.objects.filter(codename__in=["change_user", "view_user"])
    )
    Authenticator.objects.create(user=person, type="totp", data={"secret": "x"})
    client.force_login(person)
    url = reverse("admin:accounts_user_change", args=[person.pk])
    assert client.get(url).status_code == 200
    client.post(url, {"display_name": "Sara", "is_active": "on", "is_superuser": "on"})
    person.refresh_from_db()
    assert not person.is_superuser


def test_create_operator_can_run_twice(operator):
    call_command("create_operator", "boss@example.com")
    assert User.objects.count() == 1


def test_recovery_codes_are_shown_after_setup(client, operator, emailed_code):
    client.post(reverse("account_request_login_code"), {"email": operator.email})
    client.post(reverse("account_confirm_login_code"), {"code": emailed_code()})
    client.post(reverse("account_request_reauthentication_code"), {"recipient": operator.email})
    client.post(reverse("account_confirm_reauthentication_code"), {"code": emailed_code()})
    TOTP.activate(operator, generate_totp_secret())
    codes = RecoveryCodes.activate(operator).get_unused_codes()
    page = client.get(reverse("mfa_view_recovery_codes")).content.decode()
    assert len(codes) == 10 and all(code in page for code in codes)


def test_admin_does_not_expose_sign_in_secrets(client, operator):
    TOTP.activate(operator, generate_totp_secret())
    client.force_login(operator)
    assert client.get("/admin/accounts/user/").status_code == 200
    for page in ["mfa/authenticator", "usersessions/usersession", "account/emailaddress"]:
        assert client.get(f"/admin/{page}/").status_code == 404


def test_operator_can_approve_people(client, operator, make_person):
    person = make_person(approved=False)
    TOTP.activate(operator, generate_totp_secret())
    client.force_login(operator)
    data = {"action": "approve", "_selected_action": [person.pk]}
    client.post(reverse("admin:accounts_user_changelist"), data)
    person.refresh_from_db()
    assert person.is_approved
