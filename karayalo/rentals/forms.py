from django import forms
from django.utils.translation import gettext_lazy as _

from karayalo.community.money import format_money
from karayalo.listings.forms import PhotosForm

from . import services
from .models import ConditionRecord

Stage = ConditionRecord.Stage


class RequestForm(forms.Form):
    text = forms.CharField(
        label=_("Message to the owner"),
        max_length=2000,
        help_text=_("Say what you need it for and when you could collect it."),
        widget=forms.Textarea(attrs={"rows": 4}),
    )


class ApproveForm(forms.Form):
    meeting_place = forms.CharField(
        label=_("Where to meet"),
        max_length=300,
        help_text=_(
            "Only the borrower sees this. Choose a public place, such as a cafe or a shop entrance."
        ),
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class DeclineForm(forms.Form):
    reason = forms.CharField(
        label=_("Reason (optional)"),
        max_length=500,
        required=False,
        help_text=_("The borrower sees this."),
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class CancelForm(forms.Form):
    reason = forms.CharField(
        label=_("Reason"),
        max_length=400,
        help_text=_("The other person sees this."),
        widget=forms.Textarea(attrs={"rows": 3}),
    )


class ProblemForm(forms.Form):
    text = forms.CharField(
        label=_("What went wrong?"),
        max_length=2000,
        help_text=_("Say what you expected and what happened. The other person can read this too."),
        widget=forms.Textarea(attrs={"rows": 6}),
    )


class MessageForm(forms.Form):
    text = forms.CharField(
        label=_("Message"), max_length=2000, widget=forms.Textarea(attrs={"rows": 3})
    )


class SettledMixin:
    """Adds a box about the money, worded for this person and this step."""

    def add_settled(self, rental, stage, person, recording):
        due = services.money_due(rental, stage)
        if not due:
            return
        owner = person == rental.owner
        label = {
            (Stage.HANDOVER, True): _("I received %(amount)s"),
            (Stage.HANDOVER, False): _("I paid %(amount)s"),
            (Stage.RETURN, True): _("I gave back the deposit of %(amount)s"),
            (Stage.RETURN, False): _("I got my deposit of %(amount)s back"),
        }[stage, owner]
        self.fields["settled"] = forms.BooleanField(
            label=label % {"amount": format_money(due, rental.currency)},
            required=services.must_settle(rental, stage, person, recording),
            error_messages={"required": _("Settle the money first, then tick this box.")},
        )


class RecordForm(SettledMixin, PhotosForm):
    notes = forms.CharField(
        label=_("Notes (optional)"),
        max_length=1000,
        required=False,
        help_text=_("Mention any marks, damage or missing parts."),
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    def __init__(self, *args, rental, stage, person, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["photos"].label = _("Photos of the item now")
        self.add_settled(rental, stage, person, recording=True)


class ConfirmForm(SettledMixin, forms.Form):
    def __init__(self, *args, rental, stage, person, **kwargs):
        super().__init__(*args, **kwargs)
        self.add_settled(rental, stage, person, recording=False)


class ModerateForm(forms.Form):
    action = forms.ChoiceField(label=_("Decision"), widget=forms.RadioSelect)
    note = forms.CharField(
        label=_("Reason"),
        max_length=500,
        help_text=_("Both people can read this."),
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    def __init__(self, *args, rental, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["action"].choices = services.moderator_choices(rental)
