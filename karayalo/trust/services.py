"""Rules for reports, appeals and moderator actions.

Every action goes through `record`, so none can happen without saying who, when and why.
Rows are locked in one order: report, person, item, rental.
"""

from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from karayalo.accounts.limits import spend
from karayalo.accounts.models import Usage, User
from karayalo.listings.models import Listing
from karayalo.notifications.jobs import enqueue
from karayalo.rentals.models import Message, Rental
from karayalo.rentals.services import decline_open_requests, stop_rentals

from .models import AuditEntry, Report, Review

KEPT = timedelta(days=730)

Kind = Report.Kind
Action = AuditEntry.Action

# What a moderator can do about a person: (label, days). No days means no end.
WARN, WEEK, MONTH, BAN = "warn", "week", "month", "ban"
MEASURES = {
    WARN: gettext_lazy("Send a warning"),
    WEEK: gettext_lazy("Suspend for 7 days"),
    MONTH: gettext_lazy("Suspend for 30 days"),
    BAN: gettext_lazy("Ban, with no end date"),
}
DAYS = {WEEK: 7, MONTH: 30, BAN: None}


def require_moderator(moderator, *involved):
    """Nobody moderates a case they are part of."""
    if not (moderator.is_staff and moderator.is_member) or moderator in involved:
        raise PermissionDenied


def may_suspend(moderator, person):
    """Only an operator can suspend another moderator. Operators lose that role first."""
    return not person.is_superuser and (moderator.is_superuser or not person.is_staff)


def record(action, moderator, person, reason="", report=None, target="", until=None):
    entry = AuditEntry.objects.create(
        action=action,
        actor=moderator,
        person=person,
        report=report,
        target=target[:200],
        reason=reason,
        until=until,
        at=timezone.now(),
    )
    enqueue("forget_audit_entry", run_at=entry.at + KEPT, entry_id=entry.pk)
    return entry


def tell(entry):
    enqueue("moderation_email", entry_id=entry.pk)


# Reporting


def responsible(kind, target):
    """The person behind something that was reported."""
    return {
        Kind.LISTING: lambda: target.owner,
        Kind.PERSON: lambda: target,
        Kind.MESSAGE: lambda: target.sender,
        Kind.REVIEW: lambda: target.author,
    }[kind]()


def copy_of(kind, target):
    if kind == Kind.LISTING:
        return f"{target.title}\n\n{target.description}"
    if kind == Kind.PERSON:
        return "\n\n".join(filter(None, [target.display_name, target.area, target.about]))
    if kind == Kind.REVIEW:
        return f"{target.get_rating_display()}\n\n{target.text}".strip()
    return target.text


def same_target(kind, target):
    """Open reports about the same thing."""
    field = "person" if kind in (Kind.PERSON, Kind.APPEAL) else kind
    return Report.objects.filter(kind=kind, handled_at=None, **{field: target})


def judges(report):
    """The moderators who may handle this report."""
    return User.objects.moderators().exclude(pk__in=[report.reporter_id, report.person_id])


def save_report(**fields):
    report = Report.objects.create(made_at=timezone.now(), **fields)
    for moderator in judges(report):
        enqueue("report_waiting", report_id=report.pk, person_id=moderator.pk)
    return report


@transaction.atomic
def report(reporter, kind, target, reason, text=""):
    spend(reporter, Usage.Kind.REPORT)
    person = responsible(kind, target)
    if person == reporter:
        raise ValidationError(_("You cannot report yourself."))
    if kind == Kind.MESSAGE and reporter not in (target.rental.owner, target.rental.borrower):
        raise PermissionDenied
    if same_target(kind, target).filter(reporter=reporter).exists():
        raise ValidationError(_("You already reported this. A moderator will look at it."))
    where = {} if kind == Kind.PERSON else {kind.value: target}
    copy = copy_of(kind, target)
    return save_report(
        kind=kind, reporter=reporter, person=person, copy=copy, reason=reason, text=text, **where
    )


def can_appeal(person):
    """Once for each suspension."""
    if not person.is_suspended:
        return False
    since = person.suspended_at
    return not person.reports_made.filter(kind=Kind.APPEAL, made_at__gte=since).exists()


@transaction.atomic
def appeal(person, text):
    person = User.objects.select_for_update(no_key=True).get(pk=person.pk)
    if not can_appeal(person):
        raise ValidationError(_("You already appealed this suspension."))
    return save_report(
        kind=Kind.APPEAL,
        reporter=person,
        person=person,
        copy=person.suspension_reason,
        text=text,
    )


# Joining, where the community approves each person


def waiting_to_join():
    """People who confirmed their email and now wait for a moderator."""
    people = User.objects.filter(approved_at=None, is_active=True, deletion_requested_at=None)
    return people.filter(emailaddress__verified=True).distinct().order_by("date_joined")


@transaction.atomic
def approve(person, moderator):
    require_moderator(moderator, person)
    person = User.objects.select_for_update(no_key=True).get(pk=person.pk)
    if person.approved_at or not person.is_active:
        return
    person.approved_at = timezone.now()
    person.save(update_fields=["approved_at"])
    tell(record(Action.APPROVED, moderator, person))


# Deciding


def measures_for(moderator, person):
    """What this moderator can do about this person, as form choices."""
    allowed = MEASURES if may_suspend(moderator, person) else [WARN]
    return [(measure, MEASURES[measure]) for measure in allowed]


@transaction.atomic
def act(person, moderator, measure, reason, report=None):
    """Warn, suspend or ban."""
    require_moderator(moderator, person)
    person = User.objects.select_for_update(no_key=True).get(pk=person.pk)
    if person.deleted_at:
        raise ValidationError(_("This account was deleted."))
    if measure == WARN:
        tell(record(Action.WARNED, moderator, person, reason, report))
        return
    if not may_suspend(moderator, person):
        raise PermissionDenied
    days = DAYS[measure]
    person.suspended_at = timezone.now()
    person.suspended_until = person.suspended_at + timedelta(days=days) if days else None
    person.suspension_reason = reason
    person.save(update_fields=["suspended_at", "suspended_until", "suspension_reason"])
    action = Action.SUSPENDED if days else Action.BANNED
    tell(record(action, moderator, person, reason, report, until=person.suspended_until))
    stop_rentals(person, _("An account in this rental was suspended."))


@transaction.atomic
def lift(person, moderator, reason, report=None):
    require_moderator(moderator, person)
    person = User.objects.select_for_update(no_key=True).get(pk=person.pk)
    if not person.is_suspended:
        raise ValidationError(_("This account is not suspended."))
    if not may_suspend(moderator, person):
        raise PermissionDenied
    person.suspended_at = person.suspended_until = None
    person.suspension_reason = ""
    person.save(update_fields=["suspended_at", "suspended_until", "suspension_reason"])
    tell(record(Action.LIFTED, moderator, person, reason, report))


def label_of(kind, target):
    names = dict(Kind.choices)
    title = f": {target.title}" if kind == Kind.LISTING else ""
    return f"{names[kind]}{title}"


def hide(kind, target, moderator, reason, report=None):
    person = responsible(kind, target)
    if kind == Kind.PERSON:
        photo = person.photo
        person.about, person.photo = "", ""
        person.save(update_fields=["about", "photo"])
        if photo:
            transaction.on_commit(lambda: photo.storage.delete(photo.name))
    elif kind == Kind.LISTING:
        target = Listing.objects.select_for_update().get(pk=target.pk)
        target.hidden_at, target.hidden_reason = timezone.now(), reason
        target.save(update_fields=["hidden_at", "hidden_reason", "updated_at"])
        decline_open_requests(target, _("A moderator hid this item."))
    else:
        target.hidden_at = timezone.now()
        target.save(update_fields=["hidden_at"])
    tell(record(Action.HIDDEN, moderator, person, reason, report, label_of(kind, target)))


def hidden_content(person):
    """What moderators hid from this person, as (kind, thing)."""
    hidden = Q(hidden_at__isnull=False)
    return [
        *((Kind.LISTING, item) for item in person.listings.filter(hidden)),
        *((Kind.REVIEW, review) for review in person.reviews_written.filter(hidden)),
        *((Kind.MESSAGE, message) for message in Message.objects.filter(hidden, sender=person)),
    ]


HIDEABLE = {Kind.LISTING: Listing, Kind.REVIEW: Review, Kind.MESSAGE: Message}


@transaction.atomic
def show_again(kind, pk, person, moderator, reason):
    require_moderator(moderator, person)
    target = HIDEABLE[kind].objects.select_for_update().filter(pk=pk).first()
    if target is None or responsible(kind, target) != person or not target.hidden_at:
        raise ValidationError(_("This is not hidden any more."))
    target.hidden_at = None
    fields = ["hidden_at"]
    if kind == Kind.LISTING:
        target.hidden_reason = ""
        fields.append("hidden_reason")
    target.save(update_fields=fields)
    tell(record(Action.SHOWN, moderator, person, reason, target=label_of(kind, target)))


@transaction.atomic
def decide(report, moderator, reason, hide_it=False, measure=""):
    """Close a report, and every other open report about the same thing."""
    report = Report.objects.select_for_update(of=("self",)).get(pk=report.pk)
    require_moderator(moderator, report.reporter, report.person)
    if report.handled_at:
        raise ValidationError(_("Someone has already dealt with this report."))
    if report.kind == Kind.APPEAL:
        raise ValueError("Use decide_appeal.")
    kind, target = Kind(report.kind), report.target
    if measure:
        act(report.person, moderator, measure, reason, report)
    if hide_it and target and not getattr(target, "hidden_at", None):
        # `act` may have changed the person, so read them again before saving.
        target.refresh_from_db()
        hide(kind, target, moderator, reason, report)
    acted = bool(measure or hide_it)
    if not acted:
        record(Action.DISMISSED, moderator, report.person, reason, report, label_of_report(report))
    together = same_target(kind, target) if target else Report.objects.none()
    close(
        together.exclude(reporter=moderator) | Report.objects.filter(pk=report.pk), moderator, acted
    )


def label_of_report(report):
    kind = Kind(report.kind)
    return label_of(kind, report.target) if report.target else str(kind.label)


def close(reports, moderator, acted):
    now = timezone.now()
    for pk in list(reports.values_list("pk", flat=True)):
        Report.objects.filter(pk=pk).update(
            handled_at=now, handled_by=moderator, led_to_action=acted
        )
        enqueue("report_handled", report_id=pk)
        enqueue("forget_report", run_at=now + KEPT, report_id=pk)


@transaction.atomic
def decide_appeal(report, moderator, reason, accept):
    report = Report.objects.select_for_update(of=("self",)).get(pk=report.pk, kind=Kind.APPEAL)
    require_moderator(moderator, report.person)
    if report.handled_at:
        raise ValidationError(_("Someone has already dealt with this report."))
    if accept:
        lift(report.person, moderator, reason, report)
    else:
        tell(record(Action.APPEAL_REFUSED, moderator, report.person, reason, report))
    now = timezone.now()
    Report.objects.filter(pk=report.pk).update(
        handled_at=now, handled_by=moderator, led_to_action=accept
    )
    enqueue("forget_report", run_at=now + KEPT, report_id=report.pk)


# What moderators see


def open_reports(moderator):
    reports = Report.objects.filter(handled_at=None).select_related("reporter", "person")
    return reports.exclude(reporter=moderator).exclude(person=moderator)


def rentals_waiting(moderator):
    rentals = Rental.objects.exclude(attention="").select_related("owner", "borrower")
    waiting = rentals.exclude(owner=moderator).exclude(borrower=moderator)
    return waiting.order_by("attention_since")
