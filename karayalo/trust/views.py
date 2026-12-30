from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from karayalo.accounts.decorators import member_required, moderator_required
from karayalo.accounts.models import User
from karayalo.listings.models import Listing
from karayalo.rentals.models import Message, Rental
from karayalo.rentals.views import attempt

from . import reviews, services
from .forms import ActForm, AppealForm, DecideAppealForm, DecideForm, ReportForm, ReviewForm
from .models import AuditEntry, Report, Review

Kind = Report.Kind


# Reviews


@member_required
def write_review(request, public_id):
    rentals = Rental.objects.for_person(request.user).select_related("owner", "borrower")
    rental = get_object_or_404(rentals, public_id=public_id)
    if not rental.can_review(request.user):
        return redirect(rental)
    form = ReviewForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        if attempt(form, reviews.write_review, rental, request.user, data["rating"], data["text"]):
            messages.success(request, _("Review saved. Thank you."))
            return redirect(rental)
    context = {"rental": rental, "form": form, "other": rental.other(request.user)}
    return render(request, "trust/review.html", context)


# Reporting


def report_page(request, kind, target, title, back):
    form = ReportForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            saved = services.report(request.user, kind, target, data["reason"], data["text"])
        except ValidationError as error:
            form.add_error(None, error)
        else:
            if services.judges(saved).exists():
                messages.success(request, _("Reported. We will email you when it is handled."))
            else:
                messages.error(
                    request,
                    _("Your report is saved, but there is no other moderator to look at it yet."),
                )
            return redirect(back)
    context = {"form": form, "title": title, "back": back, "kind": kind}
    return render(request, "trust/report.html", context)


@member_required
def report_listing(request, public_id):
    items = Listing.objects.visible_to(request.user).exclude(owner=request.user)
    item = get_object_or_404(items, public_id=public_id)
    return report_page(request, Kind.LISTING, item, item.title, item.get_absolute_url())


@member_required
def report_person(request, public_id):
    people = User.objects.filter(is_active=True, approved_at__isnull=False)
    person = get_object_or_404(people.exclude(pk=request.user.pk), public_id=public_id)
    out_of_reach = request.user.is_out_of_contact(person) or not person.is_member
    back = "accounts:home" if out_of_reach else person.get_absolute_url()
    return report_page(request, Kind.PERSON, person, person.display_name, back)


@member_required
def report_message(request, pk):
    mine = Q(rental__owner=request.user) | Q(rental__borrower=request.user)
    received = Message.objects.filter(mine, hidden_at=None).exclude(sender=request.user)
    message = get_object_or_404(received.select_related("rental", "sender"), pk=pk)
    title = _("a message from %(name)s") % {"name": message.sender.display_name}
    back = message.rental.get_absolute_url()
    return report_page(request, Kind.MESSAGE, message, title, back)


@member_required
def report_review(request, pk):
    others = Review.objects.visible().exclude(author=request.user).select_related("subject")
    review = get_object_or_404(others, pk=pk)
    title = _("a review of %(name)s") % {"name": review.subject.display_name}
    visible = review.subject.is_member and not request.user.is_out_of_contact(review.subject)
    back = review.subject.get_absolute_url() if visible else "accounts:home"
    return report_page(request, Kind.REVIEW, review, title, back)


@login_required
def suspended(request):
    person = request.user
    if not person.is_suspended:
        return redirect("accounts:home")
    form = AppealForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if attempt(form, services.appeal, person, form.cleaned_data["text"]):
            messages.success(request, _("Appeal sent. We will email you the answer."))
            return redirect("trust:suspended")
    context = {"form": form, "can_appeal": services.can_appeal(person)}
    return render(request, "trust/suspended.html", context)


# Moderators


@moderator_required
def moderation(request):
    suspended = User.objects.filter(suspended_at__isnull=False, deleted_at=None)
    context = {
        "reports": services.open_reports(request.user),
        "rentals": services.rentals_waiting(request.user),
        "joining": services.waiting_to_join(),
        "suspended": [
            person for person in suspended.order_by("-suspended_at") if person.is_suspended
        ],
    }
    return render(request, "trust/moderation.html", context)


@require_POST
@moderator_required
def approve(request, public_id):
    services.approve(moderated_person(request, public_id), request.user)
    messages.success(request, _("Approved. We will tell them by email."))
    return redirect("trust:moderation")


@moderator_required
def report_detail(request, pk):
    reports = services.open_reports(request.user).select_related(
        "listing", "review__subject", "message__rental__owner", "message__rental__borrower"
    )
    report = get_object_or_404(reports, pk=pk)
    moderator = request.user
    data = request.POST if request.method == "POST" else None
    if report.kind == Kind.APPEAL:
        form = DecideAppealForm(data)
    else:
        form = DecideForm(data, report=report, moderator=moderator)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        if report.kind == Kind.APPEAL:
            accept = data["decision"] == "accept"
            saved = attempt(form, services.decide_appeal, report, moderator, data["reason"], accept)
        else:
            hide_it, measure = data.get("hide_it", False), data["measure"]
            saved = attempt(
                form, services.decide, report, moderator, data["reason"], hide_it, measure
            )
        if saved:
            messages.success(request, _("Decision saved."))
            return redirect("trust:moderation")
    context = {"report": report, "form": form}
    if report.message:
        # The rental's history would tell the reported person who reported them, so this goes
        # in the audit log only.
        rental = report.message.rental
        services.record(
            AuditEntry.Action.MESSAGES_READ, moderator, report.person, "", report, rental.title
        )
        context |= {"rental": rental, "conversation": rental.messages.select_related("sender")}
    if report.kind != Kind.APPEAL and report.target:
        same = services.same_target(Kind(report.kind), report.target)
        context["others"] = same.exclude(pk=report.pk).select_related("reporter")
    return render(request, "trust/report_detail.html", context)


def moderated_person(request, public_id):
    """Moderators never see their own page, or that of someone who has left."""
    people = User.objects.filter(deleted_at=None).exclude(pk=request.user.pk)
    return get_object_or_404(people, public_id=public_id)


@moderator_required
def person_detail(request, public_id):
    person = moderated_person(request, public_id)
    form = ActForm(request.POST or None, person=person, moderator=request.user)
    if request.method == "POST" and form.is_valid():
        measure, reason = form.cleaned_data["measure"], form.cleaned_data["reason"]
        if measure == ActForm.LIFT:
            saved = attempt(form, services.lift, person, request.user, reason)
        else:
            saved = attempt(form, services.act, person, request.user, measure, reason)
        if saved:
            messages.success(request, _("Saved."))
            return redirect("trust:person_detail", person.public_id)
    context = {
        "person": person,
        "form": form,
        "history": person.moderation_history.select_related("actor"),
        "reports": person.reports_received.exclude(reporter=request.user).order_by("-made_at"),
        "hidden": [
            {"kind": kind.value, "label": kind.label, "thing": thing}
            for kind, thing in services.hidden_content(person)
        ],
    }
    return render(request, "trust/person_detail.html", context)


@require_POST
@moderator_required
def show_again(request, public_id):
    person = moderated_person(request, public_id)
    kind, _separator, pk = request.POST.get("thing", "").partition("-")
    reason = request.POST.get("reason", "").strip()[:500]
    if kind in services.HIDEABLE and pk.isdecimal() and reason:
        try:
            services.show_again(Kind(kind), pk, person, request.user, reason)
            messages.success(request, _("Visible again."))
        except ValidationError as error:
            messages.error(request, error.messages[0])
    else:
        messages.error(request, _("Choose what to show again and give a reason."))
    return redirect("trust:person_detail", person.public_id)
