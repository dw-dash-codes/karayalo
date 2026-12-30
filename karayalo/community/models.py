import zoneinfo
from contextvars import ContextVar

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


def validate_time_zone(value):
    if value not in zoneinfo.available_timezones():
        raise ValidationError(_("Enter a time zone such as Asia/Karachi or Europe/Berlin."))


DEFAULT_BANNED_ITEMS = """\
Weapons and illegal goods
Drugs and medicine
Alcohol and tobacco
Food and drink
Identity documents and bank cards
Live animals
Underwear
Helmets and child car seats"""

# Set by CommunityMiddleware so that one page reads the settings once.
_current = ContextVar("community", default=None)


class Community(models.Model):
    """Settings for the one community this installation serves."""

    class SignupMode(models.TextChoices):
        OPEN = "open", _("Anyone can join")
        APPROVAL = "approval", _("A moderator approves each person")
        DOMAIN = "domain", _("Only people with certain email domains")

    name = models.CharField(_("name"), max_length=60, default="Karaya Lo")
    area_name = models.CharField(
        _("area"),
        max_length=80,
        blank=True,
        help_text=_("The place you serve, such as Islamabad and Rawalpindi."),
    )
    contact_email = models.EmailField(_("contact email"), blank=True)
    notice = models.CharField(
        _("notice on every page"),
        max_length=200,
        blank=True,
        help_text=_(
            "For example while you test the site. Search engines stay away as long as there is a "
            "notice. Clear it when you open to everyone."
        ),
    )

    country = models.CharField(
        _("country code"),
        max_length=2,
        default="PK",
        validators=[RegexValidator(r"^[A-Z]{2}$", _("Use two capital letters, such as PK."))],
    )
    currency = models.CharField(
        _("currency code"),
        max_length=3,
        default="PKR",
        validators=[RegexValidator(r"^[A-Z]{3}$", _("Use three capital letters, such as PKR."))],
    )
    currency_label = models.CharField(
        _("currency label"), max_length=5, default="Rs", help_text=_("Shown before prices.")
    )
    example_daily_price = models.PositiveIntegerField(
        _("example daily price"),
        default=1000,
        help_text=_("Where the calculator on the home page starts."),
    )
    time_zone = models.CharField(
        _("time zone"), max_length=60, default="Asia/Karachi", validators=[validate_time_zone]
    )

    map_latitude = models.DecimalField(
        _("map centre latitude"),
        max_digits=5,
        decimal_places=2,
        default="33.65",
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    map_longitude = models.DecimalField(
        _("map centre longitude"),
        max_digits=5,
        decimal_places=2,
        default="73.05",
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    search_radius_km = models.PositiveSmallIntegerField(
        _("search radius in km"),
        default=25,
        validators=[MinValueValidator(1), MaxValueValidator(500)],
    )

    signup_mode = models.CharField(
        _("who can join"), max_length=10, choices=SignupMode, default=SignupMode.OPEN
    )
    allowed_email_domains = models.TextField(
        _("email domains"),
        blank=True,
        help_text=_("One per line, such as example.edu. Subdomains must be listed separately."),
    )
    domain_badge = models.CharField(
        _("badge for these domains"),
        max_length=60,
        blank=True,
        help_text=_("State only what the email proves, such as Example University member."),
    )

    banned_items = models.TextField(
        _("items people may not list"),
        default=DEFAULT_BANNED_ITEMS,
        help_text=_("One per line. Shown to everyone who lists an item."),
    )

    new_account_days = models.PositiveSmallIntegerField(
        _("days an account counts as new"),
        default=14,
        help_text=_("New accounts have the daily limits below. Use 0 for no limits."),
    )
    new_account_listings = models.PositiveSmallIntegerField(
        _("new listings a day"), default=10, validators=[MinValueValidator(1)]
    )
    new_account_requests = models.PositiveSmallIntegerField(
        _("requests a day"), default=5, validators=[MinValueValidator(1)]
    )

    terms_url = models.URLField(_("terms page"), blank=True)
    privacy_url = models.URLField(_("privacy page"), blank=True)

    class Meta:
        verbose_name = _("community settings")
        verbose_name_plural = _("community settings")
        constraints = [
            models.CheckConstraint(condition=models.Q(pk=1), name="only_one_community"),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        if _current.get():
            _current.set(self)

    def clean(self):
        domains = [d.strip().lower().removeprefix("@") for d in self.allowed_email_domains.split()]
        self.allowed_email_domains = "\n".join(domains)
        if self.signup_mode == self.SignupMode.DOMAIN and not domains:
            raise ValidationError({"allowed_email_domains": _("Add at least one email domain.")})

    @classmethod
    def load(cls):
        if current := _current.get():
            return current
        community, _created = cls.objects.get_or_create(pk=1)
        return community

    @property
    def banned_item_list(self):
        return [line.strip() for line in self.banned_items.splitlines() if line.strip()]

    def recognises_email(self, email):
        return email.rpartition("@")[2].lower() in self.allowed_email_domains.split()

    @property
    def example_earnings(self):
        """Four days at the example price, before the home page's calculator is moved."""
        return self.example_daily_price * 4

    @property
    def example_price_step(self):
        return max(1, self.example_daily_price // 10)

    @property
    def example_price_most(self):
        return self.example_daily_price * 5
