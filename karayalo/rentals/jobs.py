"""Timed work for rentals. Each job checks that it still applies, so running twice is harmless."""

from karayalo.notifications.jobs import handles

from . import services
from .emails import send_rental_email
from .models import ConditionRecord, Rental

State = Rental.State


def load(rental_id, *states):
    rentals = Rental.objects.select_related("owner", "borrower", "listing")
    if states:
        rentals = rentals.filter(state__in=states)
    return rentals.filter(pk=rental_id).first()


@handles("rental_email")
def rental_email(rental_id, person_id, about):
    if rental := load(rental_id):
        send_rental_email(rental, person_id, about)


@handles("expire_request")
def expire_request(rental_id):
    if rental := load(rental_id, State.REQUESTED):
        services.expire(rental)


@handles("rental_starts_soon")
def rental_starts_soon(rental_id):
    rental = load(rental_id, State.APPROVED)
    if rental and rental.handover is None:
        services.tell_both(rental, "starts_soon")


@handles("handover_missing")
def handover_missing(rental_id):
    rental = load(rental_id, State.APPROVED)
    if rental and rental.handover_is_missing:
        services.tell_both(rental, "handover_missing")


@handles("rental_ends_soon")
def rental_ends_soon(rental_id):
    rental = load(rental_id, State.HANDED_OVER)
    if rental and rental.return_record is None:
        services.tell(rental, rental.borrower, "ends_soon")


@handles("rental_overdue")
def rental_overdue(rental_id):
    if rental := load(rental_id, State.HANDED_OVER):
        services.chase_overdue(rental)


def unconfirmed(record_id):
    """The rental, if this record still waits for the other person."""
    record = ConditionRecord.objects.filter(pk=record_id, confirmed_by=None).first()
    if record is None:
        return None, None
    return record, load(record.rental_id, services.STAGES[record.stage][0])


@handles("remind_to_confirm")
def remind_to_confirm(record_id):
    record, rental = unconfirmed(record_id)
    if rental:
        services.tell(rental, rental.other(record.recorded_by), "please_confirm")


@handles("step_unconfirmed")
def step_unconfirmed(record_id):
    _record, rental = unconfirmed(record_id)
    if rental:
        with services.locked(rental) as rental:
            if rental.attention != Rental.Attention.PROBLEM and unconfirmed(record_id)[1]:
                services.ask_moderators(rental, Rental.Attention.UNCONFIRMED)


@handles("forget_old_rental")
def forget_old_rental(rental_id):
    if rental := load(rental_id):
        services.forget(rental)
