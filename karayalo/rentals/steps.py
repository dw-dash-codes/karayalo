"""Says what happens next in a rental, who has to act, and by when."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from .models import ConditionRecord, Rental

State = Rental.State
Stage = ConditionRecord.Stage


@dataclass
class Step:
    title: str
    text: str = ""
    # True when this person has to do something.
    yours: bool = False
    deadline: datetime | None = None
    # (label, web address). The first is the main one.
    actions: list = field(default_factory=list)


def next_step(rental, person):
    owner = person == rental.owner
    name = {"name": rental.other(person).display_name}

    def link(page, label):
        return label, reverse(f"rentals:{page}", args=[rental.public_id])

    def confirming(record, asked, waiting):
        """The same two views for handover and return: one confirms, the other waits."""
        page = record.stage
        if record.recorded_by == person:
            return Step(waiting % name, actions=[link(page, _("See what you recorded"))])
        return Step(
            asked,
            _("%(name)s recorded it with photos. Compare them with the item.") % name,
            yours=True,
            deadline=record.recorded_at + timedelta(days=1),
            actions=[link(page, _("Check and confirm"))],
        )

    review = []
    if rental.can_review(person):
        address = reverse("trust:review", args=[rental.public_id])
        review = [(_("Review %(name)s") % name, address)]

    match rental.state:
        case State.REQUESTED if owner:
            return Step(
                _("Approve or decline"),
                _("%(name)s would like to rent this. Approving reserves the days.") % name,
                yours=True,
                deadline=rental.expires_at,
                actions=[link("approve", _("Approve")), link("decline", _("Decline"))],
            )
        case State.REQUESTED:
            return Step(
                _("Waiting for %(name)s to answer") % name,
                _("The days are not reserved yet. Do not pay anything."),
                deadline=rental.expires_at,
                actions=[link("cancel", _("Withdraw request"))],
            )
        case State.APPROVED if rental.handover:
            return confirming(
                rental.handover,
                _("Confirm the handover"),
                _("Waiting for %(name)s to confirm the handover"),
            )
        case State.APPROVED if rental.handover_is_missing:
            return Step(
                _("Did you meet?"),
                _("No handover is recorded. Record it now, or cancel to free the days."),
                yours=True,
                actions=[
                    link("handover", _("Record handover")),
                    link("cancel", _("It did not take place")),
                ],
            )
        case State.APPROVED if not rental.handover_is_open:
            return Step(
                _("The days are reserved"),
                _(
                    "Agree on a time to meet with %(name)s. You can record the handover from the "
                    "day before the first day."
                )
                % name,
                actions=[link("cancel", _("Cancel rental"))],
            )
        case State.APPROVED:
            if owner:
                text = _(
                    "Meet %(name)s and check the item together. Record the handover with "
                    "photos, then take the rent and deposit."
                )
            else:
                text = _(
                    "Meet %(name)s and check the item before you pay. They record the "
                    "handover with photos, and you confirm it."
                )
            record = link("handover", _("Record handover"))
            stop = link("cancel", _("Cancel rental"))
            return Step(
                _("Meet and hand over the item"),
                text % name,
                yours=owner,
                actions=[record, stop] if owner else [stop, record],
            )
        case State.HANDED_OVER if rental.return_record:
            return confirming(
                rental.return_record,
                _("Confirm the return"),
                _("Waiting for %(name)s to confirm the return"),
            )
        case State.HANDED_OVER if owner:
            return Step(
                _("The item is overdue") if rental.days_late else _("%(name)s has the item") % name,
                _(
                    "When it comes back, check it and return the deposit. Either of you can record "
                    "the return."
                ),
                yours=bool(rental.days_late),
                actions=[link("return", _("Record return"))],
            )
        case State.HANDED_OVER:
            return Step(
                _("Return the item now") if rental.days_late else _("You have the item"),
                _(
                    "It is due back on %(date)s. Take photos when you give it back, then record "
                    "the return."
                )
                % {"date": date_format(rental.last_day, "l j F")},
                yours=True,
                actions=[link("return", _("Record return"))],
            )
        case State.RETURNED:
            return Step(
                _("This rental is finished"),
                _("The return is confirmed. If something is not right, you can report a problem.")
                if rental.can_report_problem
                else "",
                actions=review,
            )
        case State.DISPUTED:
            return Step(
                _("A moderator is looking at this"),
                _(
                    "Add your side in the conversation. The photos are kept. A moderator can warn "
                    "or suspend an account but cannot get money back."
                ),
            )
        case State.RESOLVED:
            return Step(_("A moderator decided"), rental.closing_reason, actions=review)
        case State.DECLINED:
            return Step(_("This request was declined"), rental.closing_reason)
        case State.WITHDRAWN:
            return Step(_("This request was withdrawn"))
        case State.EXPIRED:
            return Step(_("This request ran out of time"))
    return Step(_("This rental was cancelled"), rental.closing_reason)
