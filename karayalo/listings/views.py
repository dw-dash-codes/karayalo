from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from karayalo.accounts.decorators import member_required
from karayalo.community.models import Community
from karayalo.community.money import to_major

from . import services
from .forms import (
    BlockDatesForm,
    CategoryForm,
    DatesForm,
    DetailsForm,
    NewListingForm,
    PhotosForm,
    PointForm,
    SearchForm,
)
from .models import MAX_PHOTOS, CalendarHold, Listing, SavedSearch
from .search import search, to_json

PER_PAGE = 24
MAX_SAVED_SEARCHES = 10


def show_problem(request, error):
    for message in error.messages:
        messages.error(request, message)


# Finding items


def known_point(request):
    """The place this person shared, or None. We never guess it from their network address."""
    if point := request.session.get("near"):
        return tuple(point), _("your current area")
    person = request.user
    if person.is_authenticated and person.latitude is not None:
        return (person.latitude, person.longitude), person.area or _("your area")
    return None


def search_point(request):
    """Where to measure distance from, and how to describe that place."""
    if known := known_point(request):
        return known
    community = Community.load()
    if community.area_name:
        centre = _("the centre of %(place)s") % {"place": community.area_name}
    else:
        centre = _("the centre of this community")
    return (community.map_latitude, community.map_longitude), centre


def results(request):
    form = SearchForm(request.GET)
    valid = form.is_valid()
    near, near_name = search_point(request)
    filters = form.filters()
    visible = Listing.objects.visible_to(request.user)
    items = search(filters, near, visible).for_cards() if valid else Listing.objects.none()
    page = Paginator(items, PER_PAGE).get_page(request.GET.get("page"))
    query = request.GET.copy()
    query.pop("page", None)
    stored = to_json(filters)
    context = {
        "form": form,
        "page": page,
        "query": query.urlencode(),
        "near_name": near_name,
        "stored": stored,
        "more_filters": bool(stored.keys() - {"words"}) or not valid or bool(filters.get("sort")),
        "dates": request.GET.urlencode() if filters["start"] else "",
        "start": filters["start"],
        "end": filters["end"],
        "wider": wider_searches(request, filters),
    }
    return render(request, "listings/results.html", context)


def wider_searches(request, filters):
    """Links that drop one filter each, offered when nothing matches."""
    options = [
        (("start", "end"), _("Search on any dates")),
        (("distance",), _("Search at any distance")),
        (("max_price",), _("Search at any price")),
        (("category",), _("Search in every category")),
    ]
    links = []
    for names, label in options:
        if any(filters.get(name) for name in names):
            query = request.GET.copy()
            for name in names:
                query.pop(name, None)
            links.append((label, "?" + query.urlencode()))
    return links


def next_page(request, default):
    target = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return target
    return reverse(default)


@require_POST
def set_near(request):
    """Keep a rounded point for this visit, so it never appears in a web address."""
    form = PointForm(request.POST)
    if form.is_valid():
        point = form.cleaned_data
        request.session["near"] = [str(point["latitude"]), str(point["longitude"])]
    else:
        messages.error(request, _("We could not read your location."))
    return redirect(next_page(request, "listings:results"))


def detail(request, public_id):
    items = Listing.objects.select_related("owner", "category").prefetch_related(
        "photos", "answers__question"
    )
    item = get_object_or_404(items, public_id=public_id)
    is_owner = item.owner_id == request.user.pk
    if not is_owner and not Listing.objects.visible_to(request.user).filter(pk=item.pk).exists():
        raise Http404
    form = DatesForm(request.GET if request.GET.get("start") else None)
    quote = problem = None
    if form.is_bound and form.is_valid():
        first, last = form.cleaned_data["start"], form.cleaned_data["end"]
        problem = services.why_unavailable(item, first, last)
        quote = None if problem else services.cost(item, first, last)
    context = {
        "item": item,
        "is_owner": is_owner,
        "form": form,
        "quote": quote,
        "problem": problem,
        "months": services.calendar_months(item),
    }
    return render(request, "listings/detail.html", context)


# Saved searches


@member_required
def saved_searches(request):
    if request.method == "POST":
        form = SearchForm(request.POST)
        form.is_valid()
        filters = to_json(form.filters())
        if form.errors or not filters:
            messages.error(request, _("Choose something to search for first."))
        elif request.user.saved_searches.count() >= MAX_SAVED_SEARCHES:
            messages.error(
                request,
                _("You can save up to %(max)d searches. Delete one first.")
                % {"max": MAX_SAVED_SEARCHES},
            )
        else:
            (latitude, longitude), _name = search_point(request)
            SavedSearch.objects.get_or_create(
                owner=request.user,
                filters=filters,
                defaults={"latitude": latitude, "longitude": longitude},
            )
            messages.success(request, _("Search saved. We will email you when an item matches."))
        return redirect("listings:saved_searches")
    return render(
        request,
        "listings/saved_searches.html",
        {"searches": [describe(saved) for saved in request.user.saved_searches.all()]},
    )


def describe(saved):
    """Turn stored filters into a form, so that they are shown with their normal labels."""
    form = SearchForm({**saved.filters, "max_price": None})
    form.is_valid()
    chosen = {**form.cleaned_data, "max_price": saved.filters.get("max_price")}
    return {"saved": saved, "filters": chosen, "query": search_query(saved.filters)}


def search_query(filters):
    """The web address query that repeats a stored search."""
    query = QueryDict(mutable=True)
    for name, value in filters.items():
        if name == "max_price":
            value = to_major(value, Community.load().currency)
        query[name] = value
    return query.urlencode()


@require_POST
@member_required
def delete_saved_search(request, pk):
    request.user.saved_searches.filter(pk=pk).delete()
    messages.success(request, _("Saved search deleted."))
    return redirect("listings:saved_searches")


# Lending


def own_item(request, public_id):
    items = Listing.objects.select_related("owner", "category")
    return get_object_or_404(items, public_id=public_id, owner=request.user)


@member_required
def my_items(request):
    items = request.user.listings.select_related("category").prefetch_related("photos")
    return render(request, "listings/my_items.html", {"items": items})


@member_required
def new_item(request):
    form = NewListingForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            item = services.create_draft(
                request.user, form.cleaned_data["category"], form.cleaned_data["photos"]
            )
        except ValidationError as error:
            form.add_error("photos", error)
        else:
            return redirect("listings:details", item.public_id)
    return render(request, "listings/new.html", {"form": form})


@member_required
def edit_details(request, public_id):
    item = own_item(request, public_id)
    form = DetailsForm(request.POST or None, instance=item)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                item = form.save()
                if "keep_paused" not in request.POST:
                    services.publish(item)
        except ValidationError as error:
            show_problem(request, error)
            return redirect("listings:photos", item.public_id)
        remember_place(request.user, item)
        listed = item.status == Listing.Status.ACTIVE
        messages.success(request, _("Your item is listed.") if listed else _("Changes saved."))
        return redirect(item)
    return render(request, "listings/details.html", {"form": form, "item": item})


def remember_place(person, item):
    """Use this item's area as the starting point for the person's next item."""
    changed = []
    if not person.area:
        person.area = item.area
        changed.append("area")
    if person.latitude is None and item.latitude is not None:
        person.latitude, person.longitude = item.latitude, item.longitude
        changed += ["latitude", "longitude"]
    if changed:
        person.save(update_fields=changed)


@member_required
def edit_category(request, public_id):
    item = own_item(request, public_id)
    form = CategoryForm(request.POST or None, initial={"category": item.category})
    if request.method == "POST" and form.is_valid():
        services.change_category(item, form.cleaned_data["category"])
        return redirect("listings:details", item.public_id)
    return render(request, "listings/category.html", {"form": form, "item": item})


@member_required
def edit_photos(request, public_id):
    item = own_item(request, public_id)
    form = PhotosForm()
    if request.method == "POST":
        action, _separator, pk = request.POST.get("action", "").partition("-")
        try:
            if action == "add":
                form = PhotosForm(request.POST, request.FILES)
                if form.is_valid():
                    services.add_photos(item, form.cleaned_data["photos"])
                    return redirect("listings:photos", item.public_id)
            elif action in ("first", "remove", "describe") and pk.isdecimal():
                photo = get_object_or_404(item.photos, pk=pk)
                if action == "first":
                    services.make_cover(photo)
                elif action == "remove":
                    services.remove_photo(photo)
                else:
                    photo.description = request.POST.get("description", "").strip()[:120]
                    photo.save(update_fields=["description"])
                    messages.success(request, _("Description saved."))
                return redirect("listings:photos", item.public_id)
        except ValidationError as error:
            if action == "add":
                form.add_error("photos", error)
            else:
                show_problem(request, error)
    context = {"item": item, "photos": item.photos.all(), "form": form, "max": MAX_PHOTOS}
    return render(request, "listings/photos.html", context)


@member_required
def edit_dates(request, public_id):
    item = own_item(request, public_id)
    form = BlockDatesForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.block_dates(item, form.cleaned_data["start"], form.cleaned_data["end"])
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, _("Dates blocked."))
            return redirect("listings:dates", item.public_id)
    context = {
        "item": item,
        "form": form,
        "blocks": services.upcoming_blocks(item),
        "months": services.calendar_months(item),
    }
    return render(request, "listings/dates.html", context)


@require_POST
@member_required
def unblock_dates(request, public_id, pk):
    item = own_item(request, public_id)
    get_object_or_404(item.holds, pk=pk, kind=CalendarHold.Kind.BLOCK).delete()
    messages.success(request, _("These days are free again."))
    return redirect("listings:dates", item.public_id)


@require_POST
@member_required
def change_status(request, public_id):
    item = own_item(request, public_id)
    action = request.POST.get("action")
    try:
        if action == "pause":
            services.pause(item)
            messages.success(request, _("Paused. Only you can see this item now."))
        elif action == "list":
            services.publish(item)
            messages.success(request, _("Your item is listed."))
    except ValidationError as error:
        show_problem(request, error)
        return redirect("listings:details", item.public_id)
    return redirect(item)


@member_required
def delete_item(request, public_id):
    item = own_item(request, public_id)
    if request.method == "POST":
        try:
            services.delete_listing(item)
        except ValidationError as error:
            show_problem(request, error)
            return redirect(item)
        messages.success(request, _("Item deleted."))
        return redirect("listings:my_items")
    return render(request, "listings/delete.html", {"item": item})
