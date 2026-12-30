"""All rules for rentals. Pages, jobs and moderators call these and never change a rental directly.

Every change locks the item first and then the rental. Using one order everywhere means
that two people acting at the same moment wait for each other and never block each other.
"""

from contextlib import contextmanager
from datetime import datetime, time, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.backends.postgresql.psycopg_any import DateRange
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from karayalo.accounts.limits import spend
from karayalo.accounts.models import Usage, User
from karayalo.images import open_photo, save_webp
from karayalo.listings.models import CalendarHold, Listing
from karayalo.listings.services import why_unavailable
from karayalo.notifications.jobs import enqueue

from .models import (
    MAX_CONDITION_PHOTOS,
    ConditionPhoto,
    ConditionRecord,
    Message,
    Rental,
    RentalEvent,
)

ANSWER_HOURS = 48
MORNING = 9
REMINDER_DAYS = 7
MODERATOR_AFTER_DAYS_LATE = 2
WARN_NEXT_DAYS = 3
LATE_CANCEL_DAYS = 1

PHOTOS_KEPT = timedelta(days=90)
MESSAGES_KEPT = timedelta(days=365)
UNUSED_REQUESTS_KEPT = timedelta(days=183)

# Taken from the item when a request is sent.
COPIED = [
    "title",
    "condition",
    "description",
    "area",
    "currency",
    "daily_price",
    "deposit",
    "replacement_value",
    "gap_days",
]

State = Rental.State
Stage = ConditionRecord.Stage
Kind = RentalEvent.Kind
Attention = Rental.Attention

ALLOWED = {
    State.REQUESTED: {State.APPROVED, State.DECLINED, State.WITHDRAWN, State.EXPIRED},
    State.APPROVED: {State.HANDED_OVER, State.CANCELLED},
    State.HANDED_OVER: {State.RETURNED, State.DISPUTED},
    State.RETURNED: {State.DISPUTED},
    State.DISPUTED: {State.RESOLVED},
}
NEVER_STARTED = {State.DECLINED, State.WITHDRAWN, State.EXPIRED}
CLOSED = NEVER_STARTED | {State.CANCELLED, State.RETURNED, State.RESOLVED}


# Shared steps


def start_of(day, hour=0):
    """A moment on this day in the community's time zone."""
    return timezone.make_aware(datetime.combine(day, time(hour)))


@contextmanager
def locked(rental):
    """Give a fresh copy that nobody else can change until this block ends."""
    with transaction.atomic():
        Listing.objects.select_for_update().filter(pk=rental.listing_id).first()
        rentals = Rental.objects.select_for_update(of=("self",))
        yield rentals.select_related("listing", "owner", "borrower", "hold").get(pk=rental.pk)


def require(rental, *states):
    if rental.state not in states:
        raise ValidationError(_("This rental has changed since you opened the page."))


def require_person(person, *allowed):
    if person not in allowed:
        raise PermissionDenied


def log(rental, kind, actor=None, text=""):
    RentalEvent.objects.create(rental=rental, kind=kind, actor=actor, text=text, at=timezone.now())


def change(rental, state, actor=None, text=""):
    """The only place where a rental's state changes."""
    from karayalo.trust import reviews

    if state not in ALLOWED.get(rental.state, ()):
        raise ValidationError(_("This rental has changed since you opened the page."))
    rental.state = state
    rental.closed_at = timezone.now() if state in CLOSED else None
    if state != State.DISPUTED:
        rental.attention, rental.attention_since = "", None
    rental.save()
    log(rental, Kind(state.value), actor, text)
    if state in NEVER_STARTED:
        clean_up(rental, UNUSED_REQUESTS_KEPT)
    elif state in CLOSED:
        clean_up(rental, PHOTOS_KEPT)
        clean_up(rental, MESSAGES_KEPT)
    reviews.rental_changed(rental)


def clean_up(rental, kept):
    enqueue("forget_old_rental", run_at=rental.closed_at + kept, rental_id=rental.pk)


def tell(rental, person, about):
    enqueue("rental_email", rental_id=rental.pk, person_id=person.pk, about=about)


def tell_both(rental, about):
    tell(rental, rental.owner, about)
    tell(rental, rental.borrower, about)


def ask_moderators(rental, attention):
    """Put the rental on the moderators' page and email them. Nobody judges their own rental."""
    rental.attention, rental.attention_since = attention, timezone.now()
    rental.save(update_fields=["attention", "attention_since"])
    for person in User.objects.moderators().exclude(pk__in=[rental.owner_id, rental.borrower_id]):
        tell(rental, person, "moderator")


# Asking and answering


def answer_deadline(first):
    """48 hours, or the end of the first day if sooner."""
    end = start_of(first + timedelta(days=1))
    return min(timezone.now() + timedelta(hours=ANSWER_HOURS), end)


@transaction.atomic
def request_rental(listing, borrower, first, last, text):
    spend(borrower, Usage.Kind.REQUEST)
    item = (
        Listing.objects.visible_to(borrower)
        .select_for_update(of=("self",))
        .select_related("owner")
        .filter(pk=listing.pk)
        .first()
    )
    if item is None:
        raise ValidationError(_("This item is no longer listed."))
    if item.owner_id == borrower.pk:
        raise ValidationError(_("This is your own item."))
    if problem := why_unavailable(item, first, last):
        raise ValidationError(problem)
    mine = item.rentals.filter(borrower=borrower, first_day__lte=last, last_day__gte=first)
    if mine.filter(Q(state=State.APPROVED) | Q(state=State.REQUESTED)).exists():
        raise ValidationError(_("You already asked for this item on some of these days."))
    rental = Rental.objects.create(
        listing=item,
        owner=item.owner,
        borrower=borrower,
        first_day=first,
        last_day=last,
        requested_at=timezone.now(),
        expires_at=answer_deadline(first),
        **{name: getattr(item, name) for name in COPIED},
    )
    Message.objects.create(rental=rental, sender=borrower, text=text, sent_at=timezone.now())
    log(rental, Kind.REQUESTED, borrower)
    tell(rental, rental.owner, "requested")
    enqueue("expire_request", run_at=rental.expires_at, rental_id=rental.pk)
    return rental


def approve(rental, owner, meeting_place):
    with locked(rental) as rental:
        require_person(owner, rental.owner)
        owner = rental.owner
        require(rental, State.REQUESTED)
        if rental.expires_at <= timezone.now():
            raise ValidationError(_("This request ran out of time. The borrower can ask again."))
        if not owner.is_member:
            raise ValidationError(_("Your account cannot do this at the moment."))
        if not rental.borrower.is_member:
            raise ValidationError(_("This person can no longer rent items here."))
        try:
            with transaction.atomic():
                rental.hold = CalendarHold.objects.create(
                    listing=rental.listing, days=rental.days, kind=CalendarHold.Kind.RENTAL
                )
        except IntegrityError as error:
            raise ValidationError(
                _("Some of these days are already blocked or rented, so you cannot approve this.")
            ) from error
        rental.meeting_place = meeting_place
        change(rental, State.APPROVED, owner)
        tell(rental, rental.borrower, "approved")

        reason = _("The item was rented to someone else on some of these days.")
        for request in rental.listing.rentals.filter(state=State.REQUESTED):
            if request.days.lower < rental.days.upper and rental.days.lower < request.days.upper:
                refuse(request, None, reason)

        reminder = start_of(rental.first_day - timedelta(days=1), MORNING)
        if reminder > timezone.now():
            enqueue("rental_starts_soon", run_at=reminder, rental_id=rental.pk)
        missing = start_of(rental.first_day + timedelta(days=2), MORNING)
        enqueue("handover_missing", run_at=missing, rental_id=rental.pk)
        for earlier in rental.listing.rentals.filter(state=State.HANDED_OVER):
            if earlier.days_late:
                warn_next_borrower(earlier)


def refuse(rental, owner, reason):
    rental.closing_reason = reason
    change(rental, State.DECLINED, owner, reason)
    tell(rental, rental.borrower, "declined")


def decline(rental, owner, reason=""):
    with locked(rental) as rental:
        require_person(owner, rental.owner)
        refuse(rental, owner, reason)


def decline_open_requests(listing, reason):
    """The item is being deleted or hidden. The caller has already locked it."""
    for rental in listing.rentals.select_for_update().filter(state=State.REQUESTED):
        refuse(rental, None, reason)


def withdraw(rental, borrower):
    with locked(rental) as rental:
        require_person(borrower, rental.borrower)
        change(rental, State.WITHDRAWN, borrower)
        tell(rental, rental.owner, "withdrawn")


def end_requests(person, other=None):
    """This person is blocking someone, or leaving. Their open requests end, in both directions."""
    rentals = Rental.objects.for_person(person).filter(state=State.REQUESTED)
    if other:
        rentals = rentals.for_person(other)
    for rental in rentals.order_by("pk"):
        with locked(rental) as rental:
            if rental.state != State.REQUESTED:
                continue
            if person == rental.borrower:
                change(rental, State.WITHDRAWN, person)
                tell(rental, rental.owner, "withdrawn")
            else:
                refuse(rental, person, "")


def stop_rentals(person, reason):
    """A moderator suspended this person. Nothing new starts, but an item on loan must come back."""
    end_requests(person)
    for rental in Rental.objects.for_person(person).filter(state=State.APPROVED).order_by("pk"):
        with locked(rental) as rental:
            # A recorded handover means the item may already have changed hands.
            if rental.state != State.APPROVED or rental.handover:
                continue
            rental.closing_reason = reason
            release_days(rental)
            change(rental, State.CANCELLED, None, reason)
            tell(rental, rental.other(person), "stopped")


def expire(rental):
    with locked(rental) as rental:
        if rental.state == State.REQUESTED and rental.expires_at <= timezone.now():
            change(rental, State.EXPIRED)
            tell(rental, rental.owner, "expired_owner")
            tell(rental, rental.borrower, "expired_borrower")


# Cancelling


def is_late_to_cancel(rental):
    """From the day before the first day. Not when the item or the meeting is already in doubt."""
    if rental.item_is_late or rental.handover_is_missing:
        return False
    return timezone.localdate() >= rental.first_day - timedelta(days=LATE_CANCEL_DAYS)


def release_days(rental):
    if rental.hold:
        rental.hold.delete()
        rental.hold = None


def cancel(rental, person, reason):
    with locked(rental) as rental:
        require_person(person, rental.owner, rental.borrower)
        require(rental, State.APPROVED)
        if rental.handover:
            raise ValidationError(
                _("The handover is already recorded. If something is wrong, report a problem.")
            )
        rental.cancelled_late = is_late_to_cancel(rental)
        rental.cancelled_by = person
        if rental.handover_is_missing:
            reason = _("The rental did not take place. %(reason)s") % {"reason": reason}
        rental.closing_reason = reason
        release_days(rental)
        change(rental, State.CANCELLED, person, reason)
        tell(rental, rental.other(person), "cancelled")


def late_cancellations(person):
    """How often this person cancelled late in the past year."""
    since = timezone.now() - timedelta(days=365)
    return Rental.objects.filter(
        cancelled_by=person, cancelled_late=True, closed_at__gte=since
    ).count()


def finished_rentals(person):
    return Rental.objects.for_person(person).filter(state=State.RETURNED).count()


# Handover and return


STAGES = {
    # stage: state before, state after, event when recorded
    Stage.HANDOVER: (State.APPROVED, State.HANDED_OVER, Kind.HANDOVER_RECORDED),
    Stage.RETURN: (State.HANDED_OVER, State.RETURNED, Kind.RETURN_RECORDED),
}


def money_due(rental, stage):
    """What changes hands at this step: rent and deposit first, the deposit back later."""
    return rental.total if stage == Stage.HANDOVER else rental.deposit


def must_settle(rental, stage, person, recording):
    """Whether this person has to say that the money changed hands.

    A borrower who brings the item back may record it before the deposit is returned.
    """
    if not money_due(rental, stage):
        return False
    return not (recording and stage == Stage.RETURN and person == rental.borrower)


def check_settled(rental, stage, person, recording, settled):
    if must_settle(rental, stage, person, recording) and not settled:
        raise ValidationError(_("Settle the money first, then confirm it here."))


def record_condition(rental, person, stage, uploads, notes="", settled=False):
    """One person records the item's condition with photos. The other then confirms."""
    if not 1 <= len(uploads) <= MAX_CONDITION_PHOTOS:
        raise ValidationError(
            _("Add between 1 and %(max)d photos."), params={"max": MAX_CONDITION_PHOTOS}
        )
    pictures = [open_photo(upload) for upload in uploads]
    before, _after, event = STAGES[stage]
    with locked(rental) as rental:
        require_person(person, rental.owner, rental.borrower)
        require(rental, before)
        if rental.records.filter(stage=stage).exists():
            raise ValidationError(_("This step is already recorded. Check it and confirm."))
        if stage == Stage.HANDOVER and not rental.handover_is_open:
            raise ValidationError(
                _("You can record the handover from the day before the rental starts.")
            )
        check_settled(rental, stage, person, True, settled)
        record = ConditionRecord.objects.create(
            rental=rental,
            stage=stage,
            notes=notes,
            recorded_by=person,
            recorded_at=timezone.now(),
            recorder_settled=settled,
        )
        for picture in pictures:
            image, (width, height) = save_webp(picture, 1600)
            ConditionPhoto.objects.create(record=record, image=image, width=width, height=height)
        log(rental, event, person)
        tell(rental, rental.other(person), event.value)
        for kind, wait in (("remind_to_confirm", 1), ("step_unconfirmed", 7)):
            run_at = record.recorded_at + timedelta(days=wait)
            enqueue(kind, run_at=run_at, record_id=record.pk)
        return record


def confirm_condition(rental, person, stage, settled=False):
    before, after, _event = STAGES[stage]
    with locked(rental) as rental:
        require_person(person, rental.owner, rental.borrower)
        require(rental, before)
        record = rental.records.filter(stage=stage).first()
        if record is None:
            raise ValidationError(_("This step is not recorded any more."))
        require_person(person, rental.other(record.recorded_by))
        check_settled(rental, stage, person, False, settled)
        record.confirmed_by, record.confirmed_at = person, timezone.now()
        record.confirmer_settled = settled
        record.save()
        finish_step(rental, after, person)
        tell(rental, record.recorded_by, after.value)


def finish_step(rental, state, actor, text=""):
    if state == State.HANDED_OVER:
        change(rental, state, actor, text)
        for days_before in (1, 0):
            reminder = start_of(rental.last_day - timedelta(days=days_before), MORNING)
            if reminder > timezone.now():
                enqueue("rental_ends_soon", run_at=reminder, rental_id=rental.pk)
                break
        late = start_of(rental.last_day + timedelta(days=1), MORNING)
        enqueue("rental_overdue", run_at=late, rental_id=rental.pk)
    else:
        rental.returned_at = timezone.now()
        change(rental, state, actor, text)
        item_is_back(rental)


def item_is_back(rental):
    """Free the days that are left, and reassure the next borrower if we had warned them."""
    if rental.hold:
        free_from = timezone.localdate() + timedelta(days=1 + rental.gap_days)
        if free_from <= rental.hold.days.lower:
            release_days(rental)
            rental.save(update_fields=["hold"])
        elif free_from < rental.hold.days.upper:
            rental.hold.days = DateRange(rental.hold.days.lower, free_from)
            rental.hold.save()
    if rental.listing:
        for upcoming in rental.listing.rentals.filter(state=State.APPROVED, item_is_late=True):
            upcoming.item_is_late = False
            upcoming.save(update_fields=["item_is_late"])
            tell(upcoming, upcoming.borrower, "item_is_back")


def take_back_record(rental, person, stage):
    """Remove a record made by mistake, while nobody has confirmed or questioned it."""
    before, _after, _event = STAGES[stage]
    with locked(rental) as rental:
        require(rental, before)
        record = rental.records.filter(stage=stage).first()
        if record is None:
            return
        require_person(person, record.recorded_by)
        if rental.attention in (Attention.PROBLEM, Attention.UNCONFIRMED):
            raise ValidationError(_("A moderator is looking at this record, so it has to stay."))
        record.delete()
        log(rental, Kind.RECORD_REMOVED, person)


# Problems


def report_problem(rental, person, text):
    with locked(rental) as rental:
        require_person(person, rental.owner, rental.borrower)
        if not rental.can_report_problem:
            raise ValidationError(_("You cannot report a problem at this point."))
        log(rental, Kind.PROBLEM, person, text)
        if rental.state != State.APPROVED:
            change(rental, State.DISPUTED, person)
        ask_moderators(rental, Attention.PROBLEM)
        tell(rental, rental.other(person), "problem")


@contextmanager
def moderating(rental, moderator):
    with locked(rental) as rental:
        allowed = moderator.is_staff and moderator.is_member
        if not allowed or moderator in (rental.owner, rental.borrower):
            raise PermissionDenied
        if not rental.attention:
            raise ValidationError(_("Someone has already dealt with this rental."))
        yield rental


def moderator_choices(rental):
    """What a moderator may do now, as (action, label)."""
    choices = []
    if rental.state == State.APPROVED:
        if rental.handover:
            choices.append(("complete", _("The handover happened: complete it")))
        choices.append(("cancel", _("It did not happen: cancel the rental")))
    elif rental.state == State.HANDED_OVER:
        if rental.return_record:
            choices.append(("complete", _("The item was returned: complete it")))
        choices.append(("dispute", _("It is unclear: open a dispute")))
    elif rental.state == State.DISPUTED:
        return [("resolve", _("Record the outcome and close this"))]
    return [*choices, ("dismiss", _("Take no action"))]


def moderate(rental, moderator, action, note):
    with moderating(rental, moderator) as rental:
        if action not in dict(moderator_choices(rental)):
            raise ValidationError(_("This rental has changed since you opened the page."))
        if action == "dismiss":
            rental.attention, rental.attention_since = "", None
            rental.save(update_fields=["attention", "attention_since"])
            log(rental, Kind.CHECKED, moderator, note)
            return
        if action == "complete":
            handover = rental.state == State.APPROVED
            finish_step(rental, State.HANDED_OVER if handover else State.RETURNED, moderator, note)
        elif action == "cancel":
            rental.closing_reason = note
            release_days(rental)
            change(rental, State.CANCELLED, moderator, note)
        elif action == "dispute":
            change(rental, State.DISPUTED, moderator, note)
            rental.attention = Attention.PROBLEM
            rental.save(update_fields=["attention"])
        elif action == "resolve":
            rental.closing_reason = note
            change(rental, State.RESOLVED, moderator, note)
            item_is_back(rental)
        tell_both(rental, "moderator_decided")


# Reminders. Jobs call these, and each one checks that it still applies.


def chase_overdue(rental):
    """Runs every morning until the item is back."""
    with locked(rental) as rental:
        if rental.state != State.HANDED_OVER:
            return
        tomorrow = start_of(timezone.localdate() + timedelta(days=1), MORNING)
        enqueue("rental_overdue", run_at=tomorrow, rental_id=rental.pk)
        if not rental.days_late or rental.return_record:
            return
        keep_days(rental)
        warn_next_borrower(rental)
        if rental.days_late <= REMINDER_DAYS:
            tell(rental, rental.owner, "overdue_owner")
            tell(rental, rental.borrower, "overdue_borrower")
        # Once a moderator has looked and taken no action, do not ask again.
        checked = rental.events.filter(kind=Kind.CHECKED).exists()
        if rental.days_late >= MODERATOR_AFTER_DAYS_LATE and not (rental.attention or checked):
            ask_moderators(rental, Attention.OVERDUE)


def keep_days(rental):
    """The item is still out, so nobody else can rent it today. Stops at the next reserved day."""
    if rental.hold is None:
        return
    end = timezone.localdate() + timedelta(days=1 + rental.gap_days)
    later = rental.listing.holds.filter(days__startswith__gte=rental.hold.days.upper)
    if upcoming := later.order_by("days").first():
        end = min(end, upcoming.days.lower)
    if end > rental.hold.days.upper:
        rental.hold.days = DateRange(rental.hold.days.lower, end)
        rental.hold.save()


def warn_next_borrower(rental):
    if rental.listing is None:
        return
    soon = timezone.localdate() + timedelta(days=WARN_NEXT_DAYS + rental.gap_days)
    upcoming = rental.listing.rentals.filter(
        state=State.APPROVED, item_is_late=False, first_day__lte=soon
    )
    if upcoming := upcoming.order_by("first_day").first():
        upcoming.item_is_late = True
        upcoming.save(update_fields=["item_is_late"])
        tell(upcoming, upcoming.owner, "item_is_late_owner")
        tell(upcoming, upcoming.borrower, "item_is_late_borrower")


# Messages


def read_field(rental, person):
    return "owner_read_at" if person == rental.owner else "borrower_read_at"


def mark_read(rental, person):
    Rental.objects.filter(pk=rental.pk).update(**{read_field(rental, person): timezone.now()})


def unread(rental, person):
    """Messages from the other person that this person has not opened."""
    messages = rental.messages.exclude(sender=person)
    if read_at := getattr(rental, read_field(rental, person)):
        messages = messages.filter(sent_at__gt=read_at)
    return messages


def can_message(rental):
    """While an item is reserved or on loan, people must be able to reach each other."""
    if rental.state in Rental.UNFINISHED:
        return True
    apart = rental.owner.is_out_of_contact(rental.borrower)
    suspended = rental.owner.is_suspended or rental.borrower.is_suspended
    return rental.can_message and not (apart or suspended)


def send_message(rental, sender, text):
    with locked(rental) as rental:
        require_person(sender, rental.owner, rental.borrower)
        if not can_message(rental):
            raise ValidationError(_("This conversation is closed."))
        receiver = rental.other(sender)
        # One email per visit. More messages before the person looks do not send more emails.
        if not unread(rental, receiver).exists():
            tell(rental, receiver, "message")
        Message.objects.create(rental=rental, sender=sender, text=text, sent_at=timezone.now())


# Keeping data only as long as needed


def forget(rental):
    with locked(rental) as rental:
        if rental.closed_at is None:
            return
        age = timezone.now() - rental.closed_at
        if rental.state in NEVER_STARTED:
            if age >= UNUSED_REQUESTS_KEPT:
                rental.delete()
            return
        if age >= PHOTOS_KEPT:
            for photo in ConditionPhoto.objects.filter(record__rental=rental):
                photo.delete()
        if age >= MESSAGES_KEPT:
            rental.messages.all().delete()
