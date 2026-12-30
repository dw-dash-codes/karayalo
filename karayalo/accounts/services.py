"""Rules for blocking someone and for leaving."""

from datetime import timedelta

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from allauth.usersessions.models import UserSession
from django.contrib.admin.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from karayalo.listings.services import delete_listing
from karayalo.notifications.jobs import enqueue
from karayalo.notifications.models import Job
from karayalo.rentals.models import (
    PROBLEM_DAYS,
    ConditionRecord,
    Message,
    Rental,
    RentalEvent,
)
from karayalo.rentals.services import end_requests
from karayalo.trust.models import Report

from .models import Block, BlockedAddress, Usage, User

# Time to change your mind, and for the other person to report a problem.
GRACE = timedelta(days=7)
REPORTS_WAIT = timedelta(days=30)


# Blocking


@transaction.atomic
def block(person, other):
    if person == other:
        raise ValidationError(_("You cannot block yourself."))
    # A request that is being sent right now finishes first, and is then ended below.
    both = User.objects.select_for_update(no_key=True).filter(pk__in=[person.pk, other.pk])
    list(both.order_by("pk"))
    Block.objects.get_or_create(blocker=person, blocked=other)
    end_requests(person, other)


def unblock(person, other):
    Block.objects.filter(blocker=person, blocked=other).delete()


# Leaving


def unfinished_rentals(person):
    return Rental.objects.for_person(person).filter(state__in=Rental.UNFINISHED)


@transaction.atomic
def request_deletion(person):
    person = User.objects.select_for_update(no_key=True).get(pk=person.pk)
    if person.is_staff:
        raise ValidationError(
            _("Moderators and operators cannot delete their account. Give up that role first.")
        )
    if person.deletion_requested_at:
        return
    person.deletion_requested_at = timezone.now()
    person.save(update_fields=["deletion_requested_at"])
    end_requests(person)
    enqueue("deletion_requested", person_id=person.pk)
    enqueue("delete_account", run_at=person.deletion_requested_at + GRACE, person_id=person.pk)


def keep_account(person):
    User.objects.filter(pk=person.pk, deleted_at=None).update(deletion_requested_at=None)


def must_wait(person):
    """Whether something still needs this person's account."""
    now = timezone.now()
    if now < person.deletion_requested_at + GRACE:
        return True
    if unfinished_rentals(person).exists():
        return True
    # The other person can still report a problem.
    recent = now - timedelta(days=PROBLEM_DAYS)
    if (
        Rental.objects.for_person(person)
        .filter(state=Rental.State.RETURNED, returned_at__gt=recent)
        .exists()
    ):
        return True
    # Someone who was reported must not slip away before a moderator has looked.
    reported = Report.objects.filter(person=person, handled_at=None).exists()
    return reported and now < person.deletion_requested_at + REPORTS_WAIT


@transaction.atomic
def delete_when_ready(person_id):
    """Runs every day from the end of the seven days until nothing needs the account."""
    person = User.objects.select_for_update().filter(pk=person_id, deleted_at=None).first()
    if person is None or person.deletion_requested_at is None:
        return None
    if timezone.now() < person.deletion_requested_at + GRACE:
        # The person changed their mind and then asked again. That request has its own job.
        return None
    if person.is_staff or must_wait(person):
        tomorrow = timezone.now() + timedelta(days=1)
        enqueue("delete_account", run_at=tomorrow, person_id=person.pk)
        return None
    email = person.email
    erase(person)
    return email


def erase(person):
    """Remove everything that describes this person.

    The empty account stays, because other people's rentals and reviews point to it.
    """
    addresses = {
        person.email,
        *EmailAddress.objects.filter(user=person).values_list("email", flat=True),
    }
    for email in addresses:
        if person.is_suspended:
            BlockedAddress.objects.update_or_create(
                digest=BlockedAddress.digest_of(email), defaults={"until": person.suspended_until}
            )
        Job.objects.filter(last_error__icontains=email).update(last_error="")

    for listing in person.listings.all():
        delete_listing(listing)
    person.saved_searches.all().delete()
    Block.objects.filter(Q(blocker=person) | Q(blocked=person)).delete()
    Usage.objects.filter(person=person).delete()

    # What they typed in rentals. Dates, prices and moderators' decisions stay.
    Message.objects.filter(sender=person).delete()
    ConditionRecord.objects.filter(recorded_by=person).update(notes="")
    RentalEvent.objects.filter(actor=person).update(text="")
    lent = Rental.objects.filter(owner=person)
    lent.update(meeting_place="", description="", area="")
    lent.filter(state=Rental.State.DECLINED).update(closing_reason="")
    Rental.objects.filter(cancelled_by=person).update(closing_reason="")
    person.reviews_received.all().delete()
    Report.objects.filter(person=person, kind=Report.Kind.PERSON, handled_at=None).update(copy="")

    for session in UserSession.objects.filter(user=person):
        session.end()
    UserSession.objects.filter(user=person).delete()
    EmailAddress.objects.filter(user=person).delete()
    Authenticator.objects.filter(user=person).delete()
    person.known_devices.all().delete()
    person.user_permissions.clear()
    name = _("Former member")
    LogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(User), object_id=str(person.pk)
    ).update(object_repr=name, change_message="")

    if photo := person.photo:
        storage, file = photo.storage, photo.name
        transaction.on_commit(lambda: storage.delete(file))
    person.email = f"{person.public_id}@deleted.invalid"
    person.display_name = name
    person.area = person.about = person.photo = person.suspension_reason = ""
    person.latitude = person.longitude = None
    person.adult_confirmed_at = person.approved_at = None
    person.is_active = False
    person.deleted_at = timezone.now()
    person.save()
