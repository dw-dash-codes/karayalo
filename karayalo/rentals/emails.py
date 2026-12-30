"""What each rental email says. The template adds the dates and the link."""

from django.utils.translation import gettext_lazy as _

from karayalo.accounts.models import User
from karayalo.notifications.email import absolute_url, send_template

# People can turn these off. All the others are needed to finish a rental safely.
OPTIONAL = {
    "message": "email_messages",
    "starts_soon": "email_reminders",
    "ends_soon": "email_reminders",
    "review": "email_reviews",
    "reviewed": "email_reviews",
}

# about: (subject, text). %(name)s is the other person.
TEXTS = {
    "requested": (
        _("%(name)s wants to rent your %(title)s"),
        _(
            "Read their message, then approve or decline. If you do not answer in time, the "
            "request ends."
        ),
    ),
    "withdrawn": (
        _("%(name)s withdrew their request for %(title)s"),
        _("There is nothing for you to do."),
    ),
    "expired_owner": (
        _("The request for %(title)s ran out of time"),
        _(
            "You did not answer %(name)s in time, so the request ended. If you cannot lend this "
            "item at the moment, pause it."
        ),
    ),
    "expired_borrower": (
        _("No answer about %(title)s"),
        _(
            "%(name)s did not answer in time, so your request ended. You can ask again or look for "
            "a similar item."
        ),
    ),
    "approved": (
        _("%(name)s approved your request for %(title)s"),
        _(
            "These days are reserved for you. Open the rental to see where to meet. Check the item "
            "before you pay."
        ),
    ),
    "declined": (
        _("Your request for %(title)s was declined"),
        _("You have not paid anything, and you can look for a similar item."),
    ),
    "cancelled": (
        _("%(name)s cancelled the rental of %(title)s"),
        _("The days are free again."),
    ),
    "stopped": (
        _("The rental of %(title)s was cancelled"),
        _("A moderator stopped it, so do not meet or pay. This does not count against you."),
    ),
    "review": (
        _("How was the rental of %(title)s?"),
        _(
            "Review %(name)s to help the next person decide. You cannot see each other's review "
            "until both are written or 14 days have passed."
        ),
    ),
    "reviewed": (
        _("%(name)s reviewed your rental of %(title)s"),
        _("Open the rental to read the review."),
    ),
    "starts_soon": (
        _("Get ready for %(title)s"),
        _(
            "Agree on a time with %(name)s. When you meet, check the item together and record the "
            "handover with photos before you leave."
        ),
    ),
    "handover_missing": (
        _("Did the rental of %(title)s happen?"),
        _(
            "No handover is recorded. If you met, record it now. If you did not, cancel the rental "
            "so that the days are free again."
        ),
    ),
    "handover_recorded": (
        _("Confirm the handover of %(title)s"),
        _(
            "%(name)s recorded the handover. Compare the photos with the item, then confirm. If "
            "something is wrong, say so there."
        ),
    ),
    "return_recorded": (
        _("Confirm the return of %(title)s"),
        _(
            "%(name)s recorded the return. Check the item, the photos and the deposit, then "
            "confirm. If something is wrong, say so there."
        ),
    ),
    "please_confirm": (
        _("%(name)s is waiting for you to confirm: %(title)s"),
        _(
            "They recorded a handover or return yesterday. Check it and confirm, or report a "
            "problem. After seven days a moderator will look at it."
        ),
    ),
    "handed_over": (
        _("%(name)s confirmed the handover of %(title)s"),
        _("The rental has started."),
    ),
    "ends_soon": (
        _("%(title)s is due back soon"),
        _("Agree on a time and place with %(name)s. Take photos when you give it back."),
    ),
    "returned": (
        _("The rental of %(title)s is finished"),
        _(
            "%(name)s confirmed the return. If the item or deposit is not right, you can report "
            "a problem within seven days."
        ),
    ),
    "overdue_owner": (
        _("%(title)s is overdue"),
        _(
            "%(name)s has not recorded a return. Send them a message. If you have the item back, "
            "record the return yourself."
        ),
    ),
    "overdue_borrower": (
        _("Please return %(title)s"),
        _(
            "The last day has passed and %(name)s is waiting. Agree on when to give it back, then "
            "record the return."
        ),
    ),
    "item_is_late_owner": (
        _("%(title)s may not be back for the next rental"),
        _("The item is overdue, and %(name)s is due to collect it next. Tell them what you know."),
    ),
    "item_is_late_borrower": (
        _("%(title)s may not be ready for you"),
        _(
            "The person before you has not brought it back yet. Ask %(name)s for news. You can "
            "cancel, and it will not count against you."
        ),
    ),
    "item_is_back": (
        _("%(title)s is back"),
        _("The person before you has returned the item, so your rental can go ahead."),
    ),
    "problem": (
        _("%(name)s reported a problem with %(title)s"),
        _(
            "A moderator will look at the photos and messages. You can add your side in the "
            "conversation. Moderators cannot get money back."
        ),
    ),
    "moderator_decided": (
        _("A moderator made a decision about %(title)s"),
        _("Open the rental to see it."),
    ),
    "message": (
        _("New message from %(name)s about %(title)s"),
        _("Open the rental to read it and answer."),
    ),
    "moderator": (
        _("A rental needs a moderator: %(title)s"),
        _("Open it to see why and what happened so far."),
    ),
}
WITH_REASON = {"declined", "cancelled", "stopped", "moderator_decided"}


def send_rental_email(rental, person_id, about):
    person = User.objects.filter(pk=person_id, is_active=True).first()
    if person is None or (about in OPTIONAL and not getattr(person, OPTIONAL[about])):
        return
    if about == "moderator":
        if not person.is_staff:
            return
        url = absolute_url("rentals:moderate", rental.public_id)
    else:
        url = absolute_url("rentals:detail", rental.public_id)
    names = {"title": rental.title, "name": rental.other(person).display_name}
    subject, text = TEXTS[about]
    send_template(
        person,
        "rental",
        subject=subject % names,
        text=text % names,
        rental=rental,
        reason=rental.closing_reason if about in WITH_REASON else "",
        rental_url=url,
        settings_url=absolute_url("accounts:emails") if about in OPTIONAL else "",
    )
