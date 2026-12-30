from decimal import ROUND_HALF_UP, Decimal

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from karayalo.community.models import Community
from karayalo.community.money import decimal_places, to_major, to_minor
from karayalo.images import ACCEPT

from .models import MAX_PHOTOS, Category, Listing, ListingAnswer
from .search import CHEAPEST, NEAREST, NEWEST
from .services import last_open_day


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, attrs=None):
        super().__init__(attrs, format="%Y-%m-%d")


class MoneyField(forms.DecimalField):
    """People type 1500.50. The form gives and takes the smallest unit, 150050."""

    def __init__(self, **kwargs):
        kwargs.setdefault("min_value", 0)
        kwargs.setdefault("max_value", 100_000_000)
        super().__init__(**kwargs)
        self.widget.attrs["inputmode"] = "decimal"

    def clean(self, value):
        currency = Community.load().currency
        amount = super().clean(value)
        if amount is None:
            return None
        if amount != amount.quantize(Decimal(1).scaleb(-decimal_places(currency))):
            raise forms.ValidationError(_("This currency does not use that many decimals."))
        return to_minor(amount, currency)

    def prepare_value(self, value):
        if isinstance(value, int):
            return to_major(value, Community.load().currency)
        return value


class CoordinateField(forms.DecimalField):
    """Rounds to about one kilometre before anything else sees the value."""

    def __init__(self, limit, **kwargs):
        kwargs.setdefault("required", False)
        kwargs.setdefault("widget", forms.HiddenInput)
        super().__init__(min_value=-limit, max_value=limit, **kwargs)

    def to_python(self, value):
        value = super().to_python(value)
        if value is None or not value.is_finite():
            return None
        return value.quantize(Decimal("0.01"), ROUND_HALF_UP)


class PointForm(forms.Form):
    latitude = CoordinateField(90, required=True)
    longitude = CoordinateField(180, required=True)


class PhotosInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class PhotosField(forms.FileField):
    """One or more photos. They are checked and cleaned when saved."""

    def __init__(self, **kwargs):
        attrs = {"multiple": True, "accept": ACCEPT, "data-shrink": True}
        super().__init__(widget=PhotosInput(attrs=attrs), **kwargs)

    def clean(self, data, initial=None):
        files = data if isinstance(data, list | tuple) else [data]
        files = [super(PhotosField, self).clean(file, initial) for file in files or [None]]
        if len(files) > MAX_PHOTOS:
            raise forms.ValidationError(
                _("Choose up to %(max)d photos."), params={"max": MAX_PHOTOS}
            )
        return files


class PhotosForm(forms.Form):
    photos = PhotosField(
        label=_("Photos"),
        help_text=_("Up to 8. Show the whole item and any marks or damage."),
        error_messages={"required": _("Choose at least one photo.")},
    )


class CategoryForm(forms.Form):
    category = forms.ModelChoiceField(
        Category.objects.filter(is_active=True), label=_("Category"), empty_label=_("Choose one")
    )


class NewListingForm(CategoryForm, PhotosForm):
    field_order = ["category", "photos"]


class DetailsForm(forms.ModelForm):
    replacement_value = MoneyField(
        label=_("Cost to replace it"),
        min_value=1,
        help_text=_("What a similar item would cost today. This limits the deposit."),
    )
    daily_price = MoneyField(label=_("Price per day"), help_text=_("Enter 0 to lend it for free."))
    deposit = MoneyField(
        label=_("Refundable deposit"),
        help_text=_("You return this when the item comes back. We suggest 20% of its cost."),
    )
    latitude = CoordinateField(90)
    longitude = CoordinateField(180)

    class Meta:
        model = Listing
        fields = [
            "title",
            "condition",
            "description",
            "replacement_value",
            "daily_price",
            "deposit",
            "min_days",
            "max_days",
            "gap_days",
            "area",
            "latitude",
            "longitude",
        ]
        labels = {
            "title": _("Title"),
            "description": _("Description"),
            "min_days": _("Shortest rental, in days"),
            "max_days": _("Longest rental, in days"),
            "gap_days": _("Days you need between rentals"),
            "area": _("Area"),
        }
        help_texts = {
            "title": _("Say what it is, such as Black two-piece suit."),
            "description": _("Mention what is included, and any marks or damage."),
            "gap_days": _("For cleaning or repairs. Enter 0 if you need none."),
            "area": _("A neighbourhood or sector. Never your full address."),
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 5})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("title", "condition", "description", "area"):
            self.fields[name].required = True
        if not self.instance.replacement_value:
            for name in ("replacement_value", "daily_price", "deposit"):
                self.initial.pop(name, None)
        self.questions = list(self.instance.category.questions.all())
        answers = dict(self.instance.answers.values_list("question_id", "value"))
        for question in self.questions:
            options = {"label": question.label, "required": question.is_required}
            if question.choice_list:
                choices = [("", _("Choose one")), *((c, c) for c in question.choice_list)]
                field = forms.ChoiceField(choices=choices, **options)
            else:
                field = forms.CharField(max_length=80, **options)
            field.initial = answers.get(question.pk)
            self.fields[self.question_name(question)] = field

    @staticmethod
    def question_name(question):
        return f"question_{question.pk}"

    def group(self, *names):
        return [self[name] for name in names]

    def about_fields(self):
        names = [self.question_name(question) for question in self.questions]
        return self.group("title", *names, "condition", "description")

    def money_fields(self):
        return self.group("replacement_value", "daily_price", "deposit")

    def time_fields(self):
        return self.group("min_days", "max_days", "gap_days")

    def clean(self):
        data = super().clean()
        deposit, value = data.get("deposit"), data.get("replacement_value")
        if deposit is not None and value is not None and deposit > value:
            self.add_error("deposit", _("The deposit cannot be more than the cost to replace it."))
        shortest, longest = data.get("min_days"), data.get("max_days")
        if shortest and longest and shortest > longest:
            self.add_error("max_days", _("This must be at least as long as the shortest rental."))
        if (data.get("latitude") is None) != (data.get("longitude") is None):
            data["latitude"] = data["longitude"] = None
        return data

    def save(self, commit=True):
        self.instance.currency = Community.load().currency
        listing = self.instance
        # Only these fields, so that this cannot undo what a moderator did in the meantime.
        listing.save(update_fields=[*self._meta.fields, "currency", "updated_at"])
        for question in self.questions:
            value = self.cleaned_data[self.question_name(question)]
            if value:
                ListingAnswer.objects.update_or_create(
                    listing=listing, question=question, defaults={"value": value}
                )
            else:
                ListingAnswer.objects.filter(listing=listing, question=question).delete()
        return listing


class DatesForm(forms.Form):
    """A first and last day, both included."""

    start = forms.DateField(label=_("First day"), widget=DateInput)
    end = forms.DateField(label=_("Last day"), widget=DateInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("start", "end"):
            self.fields[name].widget.attrs |= {
                "min": timezone.localdate().isoformat(),
                "max": last_open_day().isoformat(),
            }

    def clean(self):
        data = super().clean()
        start, end = data.get("start"), data.get("end")
        if start and end and end < start:
            self.add_error("end", _("The last day must be after the first day."))
        return data


class BlockDatesForm(DatesForm):
    def clean(self):
        data = super().clean()
        start, end = data.get("start"), data.get("end")
        if start and start < timezone.localdate():
            self.add_error("start", _("This day has already passed."))
        if end and end > last_open_day():
            self.add_error("end", _("Choose a day within the next 12 months."))
        return data


class SearchForm(DatesForm):
    words = forms.CharField(
        label=_("What do you need?"), max_length=100, required=False, strip=True
    )
    category = forms.ModelChoiceField(
        Category.objects.all(),
        label=_("Category"),
        required=False,
        to_field_name="slug",
        empty_label=_("Any category"),
    )
    distance = forms.TypedChoiceField(label=_("Distance"), required=False, coerce=int)
    max_price = MoneyField(label=_("Highest price per day"), required=False)
    sort = forms.ChoiceField(
        label=_("Show first"),
        required=False,
        choices=[
            ("", _("Best match")),
            (NEWEST, _("Newest")),
            (NEAREST, _("Nearest")),
            (CHEAPEST, _("Lowest price")),
        ],
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["words"].widget.input_type = "search"
        self.fields["start"].required = self.fields["end"].required = False
        furthest = Community.load().search_radius_km
        steps = [km for km in (2, 5, 10, 25, 50, 100) if km < furthest] + [furthest]
        self.fields["distance"].choices = [
            ("", _("Any distance")),
            *((km, _("Within %(km)d km") % {"km": km}) for km in steps),
        ]
        self.fields["distance"].empty_value = None

    def clean(self):
        data = super().clean()
        if bool(data.get("start")) != bool(data.get("end")) and not self.errors:
            missing = "end" if data.get("start") else "start"
            self.add_error(missing, _("Choose both days to check availability."))
        return data

    def filters(self):
        """The chosen values, ready for search() and for saving. Skips invalid fields."""
        data = dict(self.cleaned_data)
        if data.get("category"):
            data["category"] = data["category"].slug
        if not (data.get("start") and data.get("end")):
            data["start"] = data["end"] = None
        return data
