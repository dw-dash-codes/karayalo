import uuid

from allauth.account.models import EmailAddress
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.translation import gettext_lazy as _

from karayalo.community.models import Community


class UserQuerySet(models.QuerySet):
    def members(self):
        """People whose profile and items others may see. User.is_member says the same."""
        return self.filter(
            Q(suspended_at=None) | Q(suspended_until__lte=timezone.now()),
            is_active=True,
            approved_at__isnull=False,
            deletion_requested_at=None,
        )

    def moderators(self):
        return self.members().filter(is_staff=True)

    def out_of_contact_with(self, person):
        """Everyone who blocked this person or was blocked by them."""
        return self.filter(Q(blocks_made__blocked=person) | Q(blocks_received__blocker=person))


class UserManager(BaseUserManager.from_queryset(UserQuerySet)):
    use_in_migrations = True

    def create_user(self, email, display_name="", **fields):
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(email=email.strip().lower(), display_name=display_name, **fields)
        user.set_unusable_password()
        user.save(using=self._db)
        return user


class User(AbstractBaseUser, PermissionsMixin):
    """A person. One account can both lend and borrow."""

    email = models.EmailField(_("email"), unique=True)
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    display_name = models.CharField(_("name"), max_length=60)
    area = models.CharField(_("area"), max_length=80, blank=True)
    about = models.TextField(_("about you"), max_length=500, blank=True)
    photo = models.FileField(_("photo"), upload_to="people/", blank=True)
    # The usual place for this person's items and searches, to about one kilometre.
    latitude = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    longitude = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    # Emails that are not needed to finish a rental safely.
    email_messages = models.BooleanField(_("New messages about a rental"), default=True)
    email_reminders = models.BooleanField(
        _("Reminders before a rental starts and ends"), default=True
    )
    email_reviews = models.BooleanField(_("When to review, and new reviews"), default=True)

    adult_confirmed_at = models.DateTimeField(_("confirmed 18 or older"), null=True, blank=True)
    approved_at = models.DateTimeField(_("approved to join"), null=True, blank=True)
    date_joined = models.DateTimeField(_("joined"), default=timezone.now)
    is_active = models.BooleanField(
        _("active"), default=True, help_text=_("Clear this to stop the person signing in.")
    )
    is_staff = models.BooleanField(
        _("moderator or operator"),
        default=False,
        help_text=_("Allows the admin site, once two-factor sign-in is set up."),
    )

    # Only the services in the trust and accounts apps change these.
    suspended_at = models.DateTimeField(_("suspended"), null=True, blank=True)
    # Empty for a ban, which has no end.
    suspended_until = models.DateTimeField(_("suspended until"), null=True, blank=True)
    suspension_reason = models.TextField(_("reason"), blank=True)
    deletion_requested_at = models.DateTimeField(_("asked for deletion"), null=True, blank=True)
    deleted_at = models.DateTimeField(_("deleted"), null=True, blank=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["display_name"]

    class Meta:
        verbose_name = _("person")
        verbose_name_plural = _("people")
        constraints = [
            models.UniqueConstraint(Lower("email"), name="unique_email_ignoring_case"),
        ]

    def __str__(self):
        return self.display_name or str(self.public_id)

    def get_absolute_url(self):
        return reverse("accounts:profile", args=[self.public_id])

    @property
    def is_approved(self):
        return self.approved_at is not None

    @property
    def is_suspended(self):
        if self.suspended_at is None:
            return False
        return self.suspended_until is None or self.suspended_until > timezone.now()

    @property
    def is_member(self):
        """May list, ask and be seen. UserQuerySet.members finds the same people."""
        return (
            self.is_active
            and self.is_approved
            and not self.is_suspended
            and self.deletion_requested_at is None
        )

    def is_out_of_contact(self, other):
        return User.objects.out_of_contact_with(self).filter(pk=other.pk).exists()

    @property
    def badges(self):
        """Facts the software has checked. Never a promise that someone is safe."""
        emails = EmailAddress.objects.filter(user=self, verified=True).values_list(
            "email", flat=True
        )
        community = Community.load()
        badges = []
        if emails:
            badges.append(_("Email confirmed"))
        if community.domain_badge and any(community.recognises_email(e) for e in emails):
            badges.append(community.domain_badge)
        return badges

    @property
    def finished_rentals(self):
        from karayalo.rentals.services import finished_rentals

        return finished_rentals(self)

    @property
    def late_cancellations(self):
        from karayalo.rentals.services import late_cancellations

        return late_cancellations(self)

    @property
    def rating(self):
        from karayalo.trust.models import Review

        return Review.objects.visible().filter(subject=self).summary()


def display_name(user):
    return str(user)


class KnownDevice(models.Model):
    """A browser this person has signed in with. Signing in with a new one sends an email."""

    user = models.ForeignKey(User, models.CASCADE, related_name="known_devices")
    token = models.CharField(max_length=64)
    first_used = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "token"], name="device_known_once"),
        ]

    def __str__(self):
        return f"{self.user}, {self.first_used:%Y-%m-%d}"


class Block(models.Model):
    """One person does not want contact with another. It works in both directions."""

    blocker = models.ForeignKey(User, models.CASCADE, related_name="blocks_made")
    blocked = models.ForeignKey(User, models.CASCADE, related_name="blocks_received")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["blocker", "blocked"], name="blocked_once"),
            models.CheckConstraint(
                condition=~Q(blocker=models.F("blocked")), name="cannot_block_yourself"
            ),
        ]

    def __str__(self):
        return f"{self.blocker}: {self.blocked}"


class Usage(models.Model):
    """One use of something that has a daily limit. See limits.py."""

    class Kind(models.TextChoices):
        LISTING = "listing", _("New listing")
        REQUEST = "request", _("Rental request")
        REPORT = "report", _("Report")
        EXPORT = "export", _("Data download")

    person = models.ForeignKey(User, models.CASCADE, related_name="+")
    kind = models.CharField(max_length=10, choices=Kind)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["person", "kind", "at"], name="usage_by_person")]

    def __str__(self):
        return f"{self.person}: {self.kind}"


class BlockedAddress(models.Model):
    """Stops a suspended person from deleting their account and joining again at once.

    Holds a keyed hash, so the address itself cannot be read back.
    """

    digest = models.CharField(max_length=64, unique=True)
    # Empty when the person was banned.
    until = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.digest[:8]

    @staticmethod
    def digest_of(email):
        return salted_hmac(
            "karayalo.blocked-address", email.strip().lower(), algorithm="sha256"
        ).hexdigest()

    @classmethod
    def covers(cls, email):
        current = Q(until=None) | Q(until__gt=timezone.now())
        return cls.objects.filter(current, digest=cls.digest_of(email)).exists()
