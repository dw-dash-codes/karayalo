from allauth.account.decorators import reauthentication_required
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from karayalo.trust.models import Review

from . import services
from .export import build_export
from .forms import EmailChoicesForm, ProfileForm
from .models import User

REVIEWS_PER_PAGE = 20


@login_required
def account_home(request):
    return render(request, "accounts/home.html")


@login_required
def edit_profile(request):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Profile saved."))
        return redirect("accounts:home")
    # A failed save must not change the name shown in the page header.
    if form.errors:
        request.user.refresh_from_db()
    return render(request, "accounts/edit_profile.html", {"form": form})


@login_required
def email_choices(request):
    # An empty POST is a real answer here: every box was cleared.
    form = EmailChoicesForm(
        request.POST if request.method == "POST" else None, instance=request.user
    )
    if form.is_valid():
        form.save()
        messages.success(request, _("Email choices saved."))
        return redirect("accounts:home")
    return render(request, "accounts/emails.html", {"form": form})


def profile(request, public_id):
    person = get_object_or_404(User.objects.members(), public_id=public_id)
    me = request.user
    is_blocked = me.is_authenticated and me.blocks_made.filter(blocked=person).exists()
    if not is_blocked and me.is_authenticated and me.is_out_of_contact(person):
        raise Http404
    items = person.listings.visible_to(me).for_cards().order_by("-published_at")
    reviews = Review.objects.visible().filter(subject=person).select_related("author")
    context = {
        "person": person,
        "items": items,
        "is_blocked": is_blocked,
        "reviews": Paginator(reviews, REVIEWS_PER_PAGE).get_page(request.GET.get("page")),
    }
    return render(request, "accounts/profile.html", context)


# Blocking


def someone(request, public_id):
    """Another person. Works for people without a public page, such as a suspended borrower."""
    people = User.objects.filter(is_active=True, approved_at__isnull=False)
    return get_object_or_404(people.exclude(pk=request.user.pk), public_id=public_id)


@login_required
def blocked(request):
    blocks = request.user.blocks_made.select_related("blocked")
    return render(request, "accounts/blocked.html", {"blocks": blocks})


@login_required
def block(request, public_id):
    person = someone(request, public_id)
    if request.method == "POST":
        services.block(request.user, person)
        messages.success(request, _("Blocked. They are not told."))
        return redirect("accounts:blocked")
    rentals = services.unfinished_rentals(request.user).for_person(person)
    return render(request, "accounts/block.html", {"person": person, "rentals": rentals})


@require_POST
@login_required
def unblock(request, public_id):
    services.unblock(request.user, someone(request, public_id))
    messages.success(request, _("Unblocked."))
    return redirect("accounts:blocked")


# Your data. A stolen phone or an open laptop must not be enough, so both ask for a new code.


@login_required
@reauthentication_required
@never_cache
def download_data(request):
    if request.method == "POST":
        try:
            file = build_export(request.user)
        except ValidationError as error:
            messages.error(request, error.messages[0])
            return redirect("accounts:home")
        name = f"your-data-{timezone.localdate():%Y-%m-%d}.zip"
        return FileResponse(file, as_attachment=True, filename=name)
    return render(request, "accounts/data.html")


@login_required
@reauthentication_required
@never_cache
def delete_account(request):
    person = request.user
    if person.deletion_requested_at:
        return render(request, "accounts/leaving.html")
    if request.method == "POST":
        try:
            services.request_deletion(person)
        except ValidationError as error:
            messages.error(request, error.messages[0])
            return redirect("accounts:home")
        return redirect("accounts:home")
    context = {"rentals": services.unfinished_rentals(person), "days": services.GRACE.days}
    return render(request, "accounts/delete.html", context)


@require_POST
@login_required
def keep_account(request):
    services.keep_account(request.user)
    messages.success(request, _("Your account stays. Your profile and items are visible again."))
    return redirect("accounts:home")
