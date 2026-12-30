"""Emails about moderation. None of them says who made a report."""

from django.utils.translation import gettext_lazy as _

from .models import AuditEntry

Action = AuditEntry.Action

# action: (subject, text)
TEXTS = {
    Action.APPROVED: (
        _("You can start now"),
        _("A moderator approved your account. You can list items and send requests."),
    ),
    Action.HIDDEN: (
        _("A moderator hid something you posted"),
        _("Other people can no longer see it: %(target)s."),
    ),
    Action.SHOWN: (
        _("A moderator made your content visible again"),
        _("Other people can see it again: %(target)s."),
    ),
    Action.WARNED: (
        _("A warning from the moderators"),
        _("Your account stays open. If it happens again, we may suspend it."),
    ),
    Action.SUSPENDED: (
        _("Your account is suspended until %(until)s"),
        _(
            "Your profile and items are hidden, and you cannot list or rent until then. If you "
            "have an item on loan, you can still sign in to return it. You can appeal once on "
            "your account page."
        ),
    ),
    Action.BANNED: (
        _("Your account is banned"),
        _(
            "Your profile and items are hidden, and you cannot list or rent any more. If you "
            "have an item on loan, you can still sign in to return it. You can appeal once on "
            "your account page."
        ),
    ),
    Action.LIFTED: (
        _("Your account is open again"),
        _("A moderator ended the suspension. You can list and rent as before."),
    ),
    Action.APPEAL_REFUSED: (
        _("A moderator looked at your appeal"),
        _("The suspension stays as it is."),
    ),
}
