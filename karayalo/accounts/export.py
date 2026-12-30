"""Everything a person gave us, in one ZIP file.

It never includes what the person cannot already see: reviews about them that are not
published yet, reports about them, or which moderator made a decision.
"""

import json
import tempfile
import zipfile

from allauth.usersessions.models import UserSession
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.db.models import Q

from karayalo.community.money import to_major
from karayalo.rentals.models import ConditionPhoto, ConditionRecord, Message, Rental
from karayalo.trust.models import AuditEntry, Review

from .limits import spend
from .models import Usage

IN_MEMORY = 10 * 1024 * 1024

NOT_FOR_THE_PERSON = [AuditEntry.Action.DISMISSED, AuditEntry.Action.MESSAGES_READ]


def money(amount, currency):
    return f"{to_major(amount, currency)} {currency}"


def fields(thing, *names):
    return {name: getattr(thing, name) for name in names}


def about_account(person):
    names = "display_name email area about latitude longitude date_joined adult_confirmed_at"
    names += " email_messages email_reminders email_reviews suspended_at suspended_until"
    names += " suspension_reason deletion_requested_at"
    return fields(person, *names.split())


def about_listing(item):
    return fields(
        item, "title", "description", "condition", "status", "area", "latitude", "longitude"
    ) | {
        "category": item.category.name,
        "daily_price": money(item.daily_price, item.currency),
        "deposit": money(item.deposit, item.currency),
        "replacement_value": money(item.replacement_value, item.currency),
        "answers": {str(a.question): a.value for a in item.answers.all()},
        "created_at": item.created_at,
        "hidden_reason": item.hidden_reason,
        "photos": [f"items/{photo.image.name.rpartition('/')[2]}" for photo in item.photos.all()],
    }


def about_rental(rental, person):
    mine = person == rental.owner
    return fields(rental, "title", "first_day", "last_day", "requested_at", "closed_at") | {
        "state": rental.get_state_display(),
        "your_role": "owner" if mine else "borrower",
        "other_person": rental.other(person).display_name,
        "rent": money(rental.rent, rental.currency),
        "deposit": money(rental.deposit, rental.currency),
        "meeting_place": rental.meeting_place if mine else "",
        "what_you_wrote": [
            {"at": event.at, "what": event.get_kind_display(), "text": event.text}
            for event in rental.events.all()
            if event.actor_id == person.pk and event.text
        ],
    }


def collect(person):
    rentals = Rental.objects.for_person(person).select_related("owner", "borrower")
    records = ConditionRecord.objects.filter(recorded_by=person).select_related("rental")
    return {
        "account": about_account(person),
        "items": [
            about_listing(item)
            for item in person.listings.select_related("category").prefetch_related(
                "photos", "answers__question"
            )
        ],
        "rentals": [about_rental(rental, person) for rental in rentals.prefetch_related("events")],
        "messages_you_sent": [
            {"rental": message.rental.title, "at": message.sent_at, "text": message.text}
            for message in Message.objects.filter(sender=person).select_related("rental")
        ],
        "handovers_and_returns_you_recorded": [
            {
                "rental": record.rental.title,
                "step": record.get_stage_display(),
                "at": record.recorded_at,
                "notes": record.notes,
            }
            for record in records
        ],
        "reviews_you_wrote": [
            fields(review, "rating", "text", "written_at") | {"rental": review.rental.title}
            for review in person.reviews_written.select_related("rental")
        ],
        "reviews_about_you": [
            fields(review, "rating", "text", "written_at") | {"by": review.author.display_name}
            for review in Review.objects.visible().filter(subject=person).select_related("author")
        ],
        "saved_searches": [search.filters for search in person.saved_searches.all()],
        "people_you_blocked": [
            block.blocked.display_name for block in person.blocks_made.select_related("blocked")
        ],
        "reports_you_made": [
            {
                "about": report.get_kind_display(),
                "reason": report.get_reason_display(),
                "text": report.text,
                "at": report.made_at,
            }
            for report in person.reports_made.all()
        ],
        "decisions_about_you": [
            {
                "what": entry.get_action_display(),
                "about": entry.target,
                "reason": entry.reason,
                "until": entry.until,
                "at": entry.at,
            }
            for entry in person.moderation_history.exclude(action__in=NOT_FOR_THE_PERSON)
        ],
        "devices": [device.first_used for device in person.known_devices.all()],
        "signed_in_now": [
            fields(session, "created_at", "last_seen_at", "ip", "user_agent")
            for session in UserSession.objects.filter(user=person)
        ],
    }


def photos_of(person):
    if person.photo:
        yield "profile", person.photo
    for item in person.listings.prefetch_related("photos"):
        for photo in item.photos.all():
            yield "items", photo.image
    for photo in ConditionPhoto.objects.filter(Q(record__recorded_by=person)):
        yield "handovers-and-returns", photo.image


def build_export(person):
    with transaction.atomic():
        spend(person, Usage.Kind.EXPORT)
    file = tempfile.SpooledTemporaryFile(max_size=IN_MEMORY)  # noqa: SIM115
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as archive:
        text = json.dumps(collect(person), cls=DjangoJSONEncoder, indent=2, ensure_ascii=False)
        archive.writestr("your-data.json", text)
        for folder, image in photos_of(person):
            name = image.name.rpartition("/")[2]
            try:
                with image.open("rb") as picture:
                    data = picture.read()
            except FileNotFoundError:
                continue
            archive.writestr(f"{folder}/{name}", data, zipfile.ZIP_STORED)
    file.seek(0)
    return file
