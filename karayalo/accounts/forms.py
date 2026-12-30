from django import forms
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from karayalo.community.models import Community
from karayalo.images import ACCEPT, open_photo, save_webp, square

from .models import User


class SignupDetailsForm(forms.Form):
    """Extra questions on the join page. The email question comes from allauth."""

    field_order = ["display_name", "email", "area", "is_adult"]

    display_name = forms.CharField(
        label=_("Your name"),
        max_length=60,
        help_text=_("Other people see this. A first name is fine."),
        widget=forms.TextInput(attrs={"autocomplete": "given-name"}),
    )
    area = forms.CharField(
        label=_("Your area (optional)"),
        max_length=80,
        required=False,
        help_text=_("A neighbourhood or sector. Never your full address."),
    )
    is_adult = forms.BooleanField(
        label=_("I am 18 or older"),
        error_messages={"required": _("You must be 18 or older to join.")},
    )

    def signup(self, request, user):
        now = timezone.now()
        user.display_name = self.cleaned_data["display_name"]
        user.area = self.cleaned_data["area"]
        user.adult_confirmed_at = now
        if Community.load().signup_mode != Community.SignupMode.APPROVAL:
            user.approved_at = now
        user.save()


class PersonForm(forms.ModelForm):
    """Saves only its own fields.

    Saving the whole person could undo a suspension that a moderator made in the meantime.
    """

    def save(self, commit=True):
        self.instance.save(update_fields=[*self._meta.fields, *self.also_save()])
        return self.instance

    def also_save(self):
        return []


class EmailChoicesForm(PersonForm):
    class Meta:
        model = User
        fields = ["email_messages", "email_reminders", "email_reviews"]


class ProfileForm(PersonForm):
    new_photo = forms.FileField(
        label=_("Your photo (optional)"),
        required=False,
        help_text=_("A clear photo of your face helps people recognise you when you meet."),
        widget=forms.FileInput(attrs={"accept": ACCEPT, "data-shrink": True}),
    )
    remove_photo = forms.BooleanField(label=_("Remove my photo"), required=False)

    field_order = ["display_name", "new_photo", "remove_photo", "area", "about"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.photo:
            del self.fields["remove_photo"]

    def clean_new_photo(self):
        upload = self.cleaned_data["new_photo"]
        return open_photo(upload) if upload else None

    def also_save(self):
        return ["photo"]

    def save(self, commit=True):
        old = User.objects.get(pk=self.instance.pk).photo
        picture = self.cleaned_data["new_photo"]
        if picture:
            file, _size = save_webp(square(picture), 320)
            self.instance.photo.save(file.name, file, save=False)
        elif self.cleaned_data.get("remove_photo"):
            self.instance.photo = ""
        person = super().save(commit)
        if old and old.name != person.photo.name:
            transaction.on_commit(lambda: old.storage.delete(old.name))
        return person

    class Meta:
        model = User
        fields = ["display_name", "area", "about"]
        labels = {
            "display_name": _("Your name"),
            "area": _("Your area (optional)"),
            "about": _("About you (optional)"),
        }
        help_texts = {
            "area": _("A neighbourhood or sector. Never your full address."),
            "about": _("Everyone can read this, so leave out phone numbers and addresses."),
        }
        widgets = {
            "display_name": forms.TextInput(attrs={"autocomplete": "given-name"}),
            "about": forms.Textarea(attrs={"rows": 4}),
        }
