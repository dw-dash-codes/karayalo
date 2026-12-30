"""Daily limits. New accounts can list and ask only so often, and nobody can flood moderators."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext as _

from karayalo.community.models import Community

from .models import Usage, User

Kind = Usage.Kind
PER_DAY = {Kind.REPORT: 10, Kind.EXPORT: 5}


def daily_limit(person, kind):
    """The number allowed in 24 hours, or None for no limit."""
    if kind in PER_DAY:
        return PER_DAY[kind]
    community = Community.load()
    new_until = person.date_joined + timedelta(days=community.new_account_days)
    if timezone.now() >= new_until:
        return None
    if kind == Kind.LISTING:
        return community.new_account_listings
    return community.new_account_requests


def spend(person, kind):
    """Count one use, or refuse. Call inside a transaction, before locking anything else.

    The person's row stays locked until the end, so two requests at the same moment cannot
    both take the last one, and a suspension cannot slip in between.
    """
    person = User.objects.select_for_update(no_key=True).get(pk=person.pk)
    if kind != Kind.EXPORT and not person.is_member:
        raise ValidationError(_("Your account cannot do this at the moment."))
    limit = None if person.is_staff else daily_limit(person, kind)
    now = timezone.now()
    used = Usage.objects.filter(person=person, kind=kind)
    used.filter(at__lte=now - timedelta(days=1)).delete()
    if limit is not None and used.count() >= limit:
        raise ValidationError(
            _("You reached the limit of %(limit)d in 24 hours. Try again tomorrow."),
            params={"limit": limit},
        )
    Usage.objects.create(person=person, kind=kind, at=now)
