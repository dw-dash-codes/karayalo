"""Problems found in the security review before version 0.1. Each test keeps one of them fixed."""

import io
from datetime import timedelta

import pytest
from allauth.account.models import EmailAddress
from allauth.usersessions.models import UserSession
from django.contrib.sessions.models import Session
from django.core.exceptions import ImproperlyConfigured, PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from karayalo.accounts.forms import ProfileForm
from karayalo.accounts.models import BlockedAddress, User
from karayalo.community.models import Community
from karayalo.images import open_photo
from karayalo.listings import services
from karayalo.listings.forms import DetailsForm
from karayalo.listings.models import Category
from karayalo.notifications.email import send_template
from karayalo.notifications.models import Job
from karayalo.notifications.tidy import tidy
from karayalo.trust import services as trust
from karayalo.trust.models import AuditEntry

from .helpers import photo, run_jobs


def again(thing):
    return type(thing).objects.get(pk=thing.pk)


# Changing the account


def test_a_new_email_address_needs_a_fresh_code(client, sara):
    client.force_login(sara)
    response = client.post(reverse("account_email"), {"action_add": "", "email": "new@example.com"})
    assert "reauthenticate" in response.url
    assert not EmailAddress.objects.filter(email="new@example.com").exists()


def test_saving_a_profile_cannot_undo_a_suspension(sara, moderator):
    """The page was opened before the suspension and saved after it."""
    form = ProfileForm({"display_name": "Sara B", "area": "", "about": ""}, instance=again(sara))
    assert form.is_valid()
    trust.act(sara, moderator, trust.BAN, "Scam")
    form.save()
    assert again(sara).display_name == "Sara B"
    assert again(sara).is_suspended


def test_saving_an_item_cannot_show_it_again(item, moderator):
    form = DetailsForm(instance=again(item))
    data = {name: form[name].value() for name in form.fields if form[name].value() is not None}
    form = DetailsForm(data, instance=again(item))
    assert form.is_valid(), form.errors
    trust.hide(trust.Kind.LISTING, item, moderator, "Not allowed")
    form.save()
    assert again(item).hidden_at


# Uploads


def png(size, mode="RGBA"):
    data = io.BytesIO()
    Image.new(mode, size).save(data, "PNG")
    return SimpleUploadedFile("photo.png", data.getvalue())


def test_a_tiny_file_cannot_fill_the_memory():
    upload = png((5100, 5000), "1")
    assert upload.size < 100_000
    with pytest.raises(ValidationError, match="too many pixels"):
        open_photo(upload)


def test_large_photos_are_made_smaller_at_once():
    assert open_photo(png((4000, 2000))).size == (1600, 800)
    assert open_photo(photo(size=(4000, 3000))).size == (1600, 1200)


@pytest.mark.parametrize("turn", range(1, 9))
def test_photos_are_turned_upright(turn):
    """The red corner is at the top left when the picture is shown the right way up."""
    picture = Image.new("RGB", (400, 200), "blue")
    picture.paste("red", (0, 0, 100, 100))
    undo = {
        2: Image.Transpose.FLIP_LEFT_RIGHT,
        3: Image.Transpose.ROTATE_180,
        4: Image.Transpose.FLIP_TOP_BOTTOM,
        5: Image.Transpose.TRANSPOSE,
        6: Image.Transpose.ROTATE_90,
        7: Image.Transpose.TRANSVERSE,
        8: Image.Transpose.ROTATE_270,
    }
    exif = Image.Exif()
    exif[0x0112] = turn
    data = io.BytesIO()
    stored = picture.transpose(undo[turn]) if turn in undo else picture
    stored.save(data, "PNG", exif=exif)
    result = open_photo(SimpleUploadedFile("photo.png", data.getvalue()))
    assert result.size == (400, 200)
    assert result.getpixel((20, 20)) == (255, 0, 0)
    assert result.getpixel((380, 180)) == (0, 0, 255)


def test_unfinished_items_are_limited(community, sara, monkeypatch):
    monkeypatch.setattr(services, "MAX_DRAFTS", 2)
    category = Category.objects.first()
    for _each in range(2):
        services.create_draft(sara, category, [photo()])
    with pytest.raises(ValidationError, match="2 unfinished items"):
        services.create_draft(sara, category, [photo()])


# Emails


def test_a_name_cannot_break_an_email(sara, mailoutbox):
    send_template(sara, "notice", subject="Hello\rBcc: x@example.com", text="Text", link="")
    assert mailoutbox[0].subject == "Hello Bcc: x@example.com"
    assert mailoutbox[0].to == [sara.email]


# Joining with approval (A6)


@pytest.fixture
def waiting(make_person):
    return make_person("new@example.com", "Nadia", approved=False)


def test_a6_moderators_approve_people(client, waiting, moderator, mailoutbox):
    client.force_login(moderator)
    assert "Approve Nadia" in client.get(reverse("trust:moderation")).content.decode()
    client.post(reverse("trust:approve", args=[waiting.public_id]))
    assert again(waiting).is_approved
    entry = AuditEntry.objects.get()
    assert (entry.action, entry.actor, entry.person) == ("approved", moderator, waiting)
    run_jobs()
    assert "You can start now" in [m.subject for m in mailoutbox if m.to == [waiting.email]]
    assert "Approve Nadia" not in client.get(reverse("trust:moderation")).content.decode()


def test_a6_nobody_else_can_approve(client, waiting, sara):
    address = reverse("trust:approve", args=[waiting.public_id])
    for person in (sara, waiting):
        client.force_login(person)
        assert client.post(address).status_code == 404
        with pytest.raises(PermissionDenied):
            trust.approve(waiting, person)
    assert not again(waiting).is_approved


def test_a6_moderators_hear_about_new_people(
    client, community, moderator, mailoutbox, emailed_code
):
    community.signup_mode = Community.SignupMode.APPROVAL
    community.save()
    data = {"email": "new@example.com", "display_name": "Nadia", "is_adult": "on"}
    client.post(reverse("account_signup"), data)
    run_jobs()
    assert not [m for m in mailoutbox if m.to == [moderator.email]]  # Not confirmed yet.
    client.post(reverse("account_confirm_login_code"), {"code": emailed_code()})
    run_jobs()
    subjects = [m.subject for m in mailoutbox if m.to == [moderator.email]]
    assert subjects == ["Someone is waiting to join"]


# Keeping data only as long as needed


def test_old_records_are_deleted(client, community, sara, moderator):
    long_ago = timezone.now() - timedelta(days=40)
    Job.objects.create(kind="old", status="done", run_at=long_ago)
    Job.objects.create(kind="failed", status="failed", run_at=long_ago)
    Job.objects.create(kind="new", status="done")
    BlockedAddress.objects.create(digest="over", until=long_ago)
    BlockedAddress.objects.create(digest="ban", until=None)
    never = User.objects.create_user("never@example.com", "Never", date_joined=long_ago)
    EmailAddress.objects.create(user=never, email=never.email, verified=False, primary=True)
    User.objects.filter(pk=sara.pk).update(date_joined=long_ago)
    client.force_login(sara)
    client.get(reverse("accounts:home"))
    assert UserSession.objects.count() == 1

    tidy()
    assert set(Job.objects.values_list("kind", flat=True)) == {"failed", "new"}
    assert list(BlockedAddress.objects.values_list("digest", flat=True)) == ["ban"]
    assert set(User.objects.all()) == {sara, moderator}
    assert UserSession.objects.count() == 1

    Session.objects.update(expire_date=long_ago)
    tidy()
    assert not UserSession.objects.exists() and not Session.objects.exists()


# Settings for a real server


def load_settings(monkeypatch, tmp_path, **changes):
    import runpy

    values = {
        "DEBUG": "false",
        "SECRET_KEY": "k" * 50,
        "SITE_URL": "https://example.org",
        "DATABASE_URL": "postgres://nobody@localhost/none",
        "MEDIA_ROOT": str(tmp_path / "media"),
        "PRIVATE_MEDIA_ROOT": str(tmp_path / "private"),
        "TRUSTED_PROXY_COUNT": "1",
    } | changes
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    return runpy.run_path("config/settings.py")


def test_a_real_server_is_strict(monkeypatch, tmp_path):
    settings = load_settings(monkeypatch, tmp_path)
    assert settings["SESSION_COOKIE_SECURE"] and settings["CSRF_COOKIE_SECURE"]
    assert settings["SECURE_SSL_REDIRECT"] and settings["SECURE_HSTS_SECONDS"]
    assert settings["ALLOWED_HOSTS"] == []


@pytest.mark.parametrize("key", ["", "development-only", "short"])
def test_a_real_server_needs_a_strong_secret(monkeypatch, tmp_path, key):
    with pytest.raises(ImproperlyConfigured, match="SECRET_KEY"):
        load_settings(monkeypatch, tmp_path, SECRET_KEY=key)


def test_private_photos_cannot_sit_in_the_public_folder(monkeypatch, tmp_path):
    inside = str(tmp_path / "media" / "private")
    with pytest.raises(ImproperlyConfigured, match="PRIVATE_MEDIA_ROOT"):
        load_settings(monkeypatch, tmp_path, PRIVATE_MEDIA_ROOT=inside)
