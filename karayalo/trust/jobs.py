"""Emails and timed work for reviews and moderation. Every job is safe to run twice."""

from allauth.account.signals import email_confirmed
from django.dispatch import receiver
from django.utils.formats import date_format
from django.utils.timezone import localtime
from django.utils.translation import gettext as _

from karayalo.accounts.models import User
from karayalo.notifications.email import absolute_url, send_template
from karayalo.notifications.jobs import enqueue, handles
from karayalo.rentals.models import Rental
from karayalo.rentals.services import tell as tell_about_rental

from .emails import TEXTS
from .models import AuditEntry, Report
from .services import waiting_to_join


@handles("ask_for_reviews")
def ask_for_reviews(rental_id):
    rental = Rental.objects.select_related("owner", "borrower").filter(pk=rental_id).first()
    for person in (rental.owner, rental.borrower) if rental else ():
        if rental.can_review(person):
            tell_about_rental(rental, person, "review")


@handles("review_published")
def review_published(rental_id):
    """The 14 days are over and only one person wrote. With two reviews, both were told."""
    rental = Rental.objects.filter(pk=rental_id).first()
    reviews = list(rental.reviews.select_related("subject")) if rental else []
    if len(reviews) == 1 and reviews[0].is_visible:
        tell_about_rental(rental, reviews[0].subject, "reviewed")


def send(person, subject, text, link, reason=""):
    send_template(person, "notice", subject=subject, text=text, link=link, reason=reason)


@handles("moderation_email")
def moderation_email(entry_id):
    entry = AuditEntry.objects.select_related("person").filter(pk=entry_id).first()
    if entry is None or not entry.person.is_active:
        return
    until = date_format(localtime(entry.until), "j F Y, H:i") if entry.until else ""
    names = {"target": entry.target, "until": until}
    subject, text = TEXTS[entry.action]
    link = absolute_url("accounts:home")
    send(entry.person, subject % names, text % names, link, entry.reason)


@receiver(email_confirmed)
def ask_moderators_to_approve(request, email_address, **kwargs):
    person = email_address.user
    if not person.is_approved and person.is_active:
        for moderator in User.objects.moderators():
            enqueue("member_waiting", person_id=person.pk, moderator_id=moderator.pk)


@handles("member_waiting")
def member_waiting(person_id, moderator_id):
    moderator = User.objects.moderators().filter(pk=moderator_id).first()
    if moderator and waiting_to_join().filter(pk=person_id).exists():
        text = _("Open the moderation page to see who it is and approve them.")
        link = absolute_url("trust:moderation")
        send(moderator, _("Someone is waiting to join"), text, link)


@handles("report_waiting")
def report_waiting(report_id, person_id):
    report = Report.objects.filter(pk=report_id, handled_at=None).first()
    moderator = User.objects.moderators().filter(pk=person_id).first()
    if report and moderator:
        appeal = report.kind == Report.Kind.APPEAL
        subject = _("An appeal is waiting") if appeal else _("A report is waiting")
        text = _("Open it to see what happened. Do not reply to this email.")
        send(moderator, subject, text, absolute_url("trust:report_detail", report.pk))


@handles("report_handled")
def report_handled(report_id):
    report = Report.objects.select_related("reporter").filter(pk=report_id).first()
    if report is None or not report.reporter.is_active:
        return
    if report.led_to_action:
        text = _("Thank you. A moderator looked at what you reported and took action.")
    else:
        text = _(
            "Thank you. A moderator looked at what you reported and took no action this time. If "
            "you do not want contact with this person, you can block them on their profile."
        )
    send(report.reporter, _("We looked at your report"), text, absolute_url("accounts:blocked"))


@handles("forget_report")
def forget_report(report_id):
    Report.objects.filter(pk=report_id, handled_at__isnull=False).delete()


@handles("forget_audit_entry")
def forget_audit_entry(entry_id):
    AuditEntry.objects.filter(pk=entry_id).delete()
