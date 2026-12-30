"""Rules for reviews. Both people write without seeing what the other one wrote."""

from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone
from django.utils.translation import gettext as _

from karayalo.notifications.jobs import enqueue
from karayalo.rentals.models import Rental
from karayalo.rentals.services import locked, tell

from .models import Review

State = Rental.State
ASK_AFTER = timedelta(days=1)


def rental_changed(rental):
    """rentals.services.change calls this after every change."""
    if rental.state == State.DISPUTED:
        # Nobody publishes a first word while a moderator is looking.
        rental.reviews.filter(visible_from__gt=timezone.now()).update(visible_from=None)
    elif rental.review_deadline:
        waiting = rental.reviews.filter(visible_from=None)
        if waiting.update(visible_from=rental.review_deadline):
            publish_later(rental)
        enqueue("ask_for_reviews", run_at=timezone.now() + ASK_AFTER, rental_id=rental.pk)


def publish_later(rental):
    enqueue("review_published", run_at=rental.review_deadline, rental_id=rental.pk)


def write_review(rental, author, rating, text=""):
    with locked(rental) as rental:
        if author not in (rental.owner, rental.borrower):
            raise PermissionDenied
        author = rental.owner if author == rental.owner else rental.borrower
        if not rental.can_review(author):
            raise ValidationError(_("You cannot review this rental now."))
        first = not rental.reviews.exists()
        review = Review.objects.create(
            rental=rental,
            author=author,
            subject=rental.other(author),
            rating=rating,
            text=text,
            written_at=timezone.now(),
            visible_from=rental.review_deadline if first else timezone.now(),
        )
        if first:
            publish_later(rental)
        else:
            rental.reviews.filter(visible_from__gt=timezone.now()).update(
                visible_from=timezone.now()
            )
            for person in (rental.owner, rental.borrower):
                tell(rental, person, "reviewed")
        return review
