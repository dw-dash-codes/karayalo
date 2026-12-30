from karayalo.accounts.models import User
from karayalo.notifications.email import absolute_url, send_template
from karayalo.notifications.jobs import enqueue, handles

from .models import Listing, SavedSearch
from .search import from_json, search


@handles("match_saved_searches")
def match_saved_searches(listing_id):
    """Queue one email for each person whose saved search finds the new item."""
    item = Listing.objects.filter(pk=listing_id).first()
    if item is None:
        return
    searches = SavedSearch.objects.exclude(owner=item.owner_id).filter(
        owner__in=User.objects.members()
    )
    searches = searches.exclude(owner__in=User.objects.out_of_contact_with(item.owner))
    told = set()
    for saved in searches.exclude(matches=item).iterator():
        near = (saved.latitude, saved.longitude)
        only_this = Listing.objects.filter(pk=item.pk)
        if search(from_json(saved.filters), near, only_this).exists():
            saved.matches.add(item)
            if saved.owner_id not in told:
                told.add(saved.owner_id)
                enqueue("email_saved_search_match", search_id=saved.pk, listing_id=item.pk)


@handles("email_saved_search_match")
def email_saved_search_match(search_id, listing_id):
    saved = SavedSearch.objects.select_related("owner").filter(pk=search_id).first()
    item = saved and Listing.objects.visible_to(saved.owner).filter(pk=listing_id).first()
    if saved is None or item is None or not saved.owner.is_member:
        return
    send_template(
        saved.owner,
        "saved_search_match",
        item=item,
        item_url=absolute_url("listings:detail", item.public_id),
        searches_url=absolute_url("listings:saved_searches"),
    )
