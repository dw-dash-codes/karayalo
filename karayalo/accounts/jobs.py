import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils.translation import gettext as _

from karayalo.community.models import Community
from karayalo.notifications.email import absolute_url, send_template
from karayalo.notifications.jobs import handles

from .models import User

logger = logging.getLogger(__name__)


@handles("deletion_requested")
def deletion_requested(person_id):
    """Sent at once, so that someone whose account was taken over can stop it."""
    person = User.objects.filter(pk=person_id, deleted_at=None).first()
    if person is None or person.deletion_requested_at is None:
        return
    send_template(
        person,
        "notice",
        subject=_("We will delete your account in 7 days"),
        text=_(
            "Your profile and items are hidden now. If a rental is not finished, we wait until it "
            "is. To keep your account, sign in and choose Keep my account."
        ),
        link=absolute_url("accounts:home"),
    )


@handles("delete_account")
def delete_account(person_id):
    from .services import delete_when_ready

    if email := delete_when_ready(person_id):
        # The account is already gone, so a failed email must not undo or repeat anything.
        transaction.on_commit(lambda: say_goodbye(email))


def say_goodbye(email):
    name = Community.load().name
    try:
        send_mail(
            _("Your %(name)s account is deleted") % {"name": name},
            _(
                "Your profile, items, photos and messages are gone. Finished rentals and the "
                "reviews you wrote stay under the name Former member.\n\n%(name)s\n%(site)s\n"
            )
            % {"name": name, "site": settings.SITE_URL},
            None,
            [email],
        )
    except Exception:
        logger.exception("Could not send the last email about a deleted account")
