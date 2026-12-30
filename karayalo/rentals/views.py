from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import cache_control

from karayalo.accounts.decorators import is_moderator, member_required, moderator_required
from karayalo.listings import services as listing_services
from karayalo.listings.forms import DatesForm
from karayalo.listings.models import Listing

from . import services
from .forms import (
    ApproveForm,
    CancelForm,
    ConfirmForm,
    DeclineForm,
    MessageForm,
    ModerateForm,
    ProblemForm,
    RecordForm,
    RequestForm,
)
from .models import ConditionPhoto, ConditionRecord, Rental, RentalEvent
from .steps import next_step

State = Rental.State
FINISHED_PER_PAGE = 20


def get_rental(request, public_id):
    rentals = Rental.objects.for_person(request.user).select_related("owner", "borrower", "listing")
    return get_object_or_404(rentals, public_id=public_id)


def attempt(form, action, *args, **kwargs):
    """Run a rule. If it refuses, show the reason on the form and return False."""
    try:
        action(*args, **kwargs)
    except ValidationError as error:
        form.add_error(None, error)
        return False
    return True


@member_required
def request_item(request, public_id):
    visible = Listing.objects.visible_to(request.user)
    items = visible.select_related("owner").exclude(owner=request.user)
    item = get_object_or_404(items, public_id=public_id)
    dates = DatesForm(request.GET)
    if not dates.is_valid():
        return redirect(item)
    first, last = dates.cleaned_data["start"], dates.cleaned_data["end"]
    if request.method == "GET" and (reason := listing_services.why_unavailable(item, first, last)):
        messages.error(request, reason)
        return redirect(item)
    form = RequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        text = form.cleaned_data["text"]
        if attempt(form, services.request_rental, item, request.user, first, last, text):
            messages.success(request, _("Request sent."))
            rental = request.user.rentals_as_borrower.filter(listing=item).first()
            return redirect(rental)
    context = {
        "item": item,
        "form": form,
        "first": first,
        "last": last,
        "quote": listing_services.cost(item, first, last),
    }
    return render(request, "rentals/request.html", context)


# Your rentals


def with_steps(rentals, person):
    return [
        {
            "rental": rental,
            "step": next_step(rental, person),
            "unread": rental.can_message and services.unread(rental, person).exists(),
            "other": rental.other(person),
            "lending": rental.owner == person,
            "can_review": rental.can_review(person),
        }
        for rental in rentals
    ]


@login_required
def my_rentals(request):
    rentals = (
        Rental.objects.for_person(request.user)
        .select_related("owner", "borrower", "listing")
        .prefetch_related("records__recorded_by", "listing__photos", "reviews")
    )
    open_now = Q(state=State.REQUESTED) | Q(state__in=Rental.UNFINISHED)
    current = with_steps(rentals.filter(open_now).order_by("first_day"), request.user)
    finished = Paginator(rentals.exclude(open_now).order_by("-closed_at"), FINISHED_PER_PAGE)
    page = finished.get_page(request.GET.get("page"))
    context = {
        "yours": [row for row in current if row["step"].yours],
        "waiting": [row for row in current if not row["step"].yours],
        "finished": with_steps(page, request.user),
        "page": page,
    }
    return render(request, "rentals/list.html", context)


@login_required
def detail(request, public_id):
    rental = get_rental(request, public_id)
    form = MessageForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        text = form.cleaned_data["text"]
        if attempt(form, services.send_message, rental, request.user, text):
            return redirect(rental.get_absolute_url() + "#conversation")
    services.mark_read(rental, request.user)
    context = rental_context(rental) | {
        "other": rental.other(request.user),
        "lending": rental.owner == request.user,
        "step": next_step(rental, request.user),
        "form": form,
        "can_message": services.can_message(rental),
        "is_blocked": request.user.blocks_made.filter(blocked=rental.other(request.user)).exists(),
        "conversation": rental.messages.select_related("sender"),
        "my_review": rental.review_by(request.user),
        "their_review": next(
            (r for r in rental.reviews.all() if r.subject == request.user and r.is_visible), None
        ),
    }
    return render(request, "rentals/detail.html", context)


def rental_context(rental):
    return {
        "rental": rental,
        "records": rental.records.select_related("recorded_by", "confirmed_by").prefetch_related(
            "photos"
        ),
        "events": rental.events.select_related("actor"),
    }


# Decisions. Each one has its own page that explains the effect first.


@login_required
def approve(request, public_id):
    rental = get_rental(request, public_id)
    if rental.owner != request.user or rental.state != State.REQUESTED:
        return redirect(rental)
    form = ApproveForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        place = form.cleaned_data["meeting_place"]
        if attempt(form, services.approve, rental, request.user, place):
            messages.success(request, _("Approved. The days are reserved."))
            return redirect(rental)
    context = {"rental": rental, "form": form}
    return render(request, "rentals/approve.html", context)


@login_required
def decline(request, public_id):
    rental = get_rental(request, public_id)
    if rental.owner != request.user or rental.state != State.REQUESTED:
        return redirect(rental)
    form = DeclineForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if attempt(form, services.decline, rental, request.user, form.cleaned_data["reason"]):
            messages.success(request, _("Request declined."))
            return redirect(rental)
    return render(request, "rentals/decline.html", {"rental": rental, "form": form})


@login_required
def cancel(request, public_id):
    """Withdraw a request, or cancel an approved rental."""
    rental = get_rental(request, public_id)
    if rental.state == State.REQUESTED and rental.borrower == request.user:
        if request.method == "POST":
            try:
                services.withdraw(rental, request.user)
                messages.success(request, _("Request withdrawn."))
            except ValidationError as error:
                messages.error(request, error.message)
            return redirect(rental)
        return render(request, "rentals/withdraw.html", {"rental": rental})
    if rental.state != State.APPROVED or rental.handover:
        return redirect(rental)
    form = CancelForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if attempt(form, services.cancel, rental, request.user, form.cleaned_data["reason"]):
            messages.success(request, _("Rental cancelled."))
            return redirect(rental)
    context = {"rental": rental, "form": form, "late": services.is_late_to_cancel(rental)}
    return render(request, "rentals/cancel.html", context)


@login_required
def step(request, public_id, stage):
    """Record a handover or return, confirm it, or see what you recorded."""
    rental = get_rental(request, public_id)
    stage = ConditionRecord.Stage(stage)
    if rental.state != services.STAGES[stage][0]:
        return redirect(rental)
    person = request.user
    record = rental.handover if stage == ConditionRecord.Stage.HANDOVER else rental.return_record
    options = {"rental": rental, "stage": stage, "person": person}
    context = {"rental": rental, "record": record, "stage": stage, "other": rental.other(person)}

    if record is None:
        form = RecordForm(request.POST or None, request.FILES or None, **options)
        if request.method == "POST" and form.is_valid():
            data = form.cleaned_data
            photos, notes = data["photos"], data["notes"]
            settled = data.get("settled", False)
            if attempt(
                form, services.record_condition, rental, person, stage, photos, notes, settled
            ):
                messages.success(request, _("Recorded. We asked the other person to confirm."))
                return redirect(rental)
        return render(request, "rentals/record.html", context | {"form": form})

    if record.recorded_by == person:
        if request.method == "POST":
            try:
                services.take_back_record(rental, person, stage)
                messages.success(request, _("Record removed."))
            except ValidationError as error:
                messages.error(request, error.message)
            return redirect(rental)
        return render(request, "rentals/recorded.html", context)

    form = ConfirmForm(request.POST if request.method == "POST" else None, **options)
    if request.method == "POST" and form.is_valid():
        settled = form.cleaned_data.get("settled", False)
        if attempt(form, services.confirm_condition, rental, person, stage, settled):
            messages.success(request, _("Confirmed."))
            return redirect(rental)
    earlier = rental.handover if stage == ConditionRecord.Stage.RETURN else None
    return render(request, "rentals/confirm.html", context | {"form": form, "earlier": earlier})


@login_required
def problem(request, public_id):
    rental = get_rental(request, public_id)
    if not rental.can_report_problem:
        return redirect(rental)
    form = ProblemForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if attempt(form, services.report_problem, rental, request.user, form.cleaned_data["text"]):
            messages.success(request, _("Reported. A moderator will look at it."))
            return redirect(rental)
    return render(request, "rentals/problem.html", {"rental": rental, "form": form})


@login_required
@cache_control(private=True, max_age=300)
def photo(request, public_id, pk):
    """Condition photos never have a public address. Every view checks who is asking."""
    rental = get_object_or_404(Rental, public_id=public_id)
    involved = request.user in (rental.owner, rental.borrower)
    if not involved and not (rental.attention and is_moderator(request.user)):
        raise Http404
    picture = get_object_or_404(ConditionPhoto, pk=pk, record__rental=rental)
    return FileResponse(picture.image.open("rb"), content_type="image/webp")


# Moderators


@moderator_required
def moderate(request, public_id):
    rentals = Rental.objects.exclude(owner=request.user).exclude(borrower=request.user)
    rental = get_object_or_404(rentals.exclude(attention=""), public_id=public_id)
    form = ModerateForm(request.POST or None, rental=rental)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        if attempt(form, services.moderate, rental, request.user, data["action"], data["note"]):
            messages.success(request, _("Decision saved."))
            return redirect("trust:moderation")
    context = rental_context(rental) | {"form": form}
    # Private messages are opened only when someone reported a problem, and that is logged.
    if rental.attention == Rental.Attention.PROBLEM:
        services.log(rental, RentalEvent.Kind.MESSAGES_READ, request.user)
        context["conversation"] = rental.messages.select_related("sender")
    return render(request, "rentals/moderate.html", context)
