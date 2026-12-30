from django import forms
from django.utils.translation import gettext_lazy as _

from . import services
from .models import Report, Review

HIDE_LABELS = {
    Report.Kind.LISTING: _("Hide this item"),
    Report.Kind.PERSON: _("Remove their photo and the text about them"),
    Report.Kind.MESSAGE: _("Hide this message"),
    Report.Kind.REVIEW: _("Hide this review"),
}


class ReviewForm(forms.Form):
    rating = forms.TypedChoiceField(
        label=_("Your rating"), choices=Review.Rating, coerce=int, widget=forms.RadioSelect
    )
    text = forms.CharField(
        label=_("What should the next person know? (optional)"),
        max_length=1000,
        required=False,
        help_text=_("Everyone can read this. Leave out phone numbers and addresses."),
        widget=forms.Textarea(attrs={"rows": 5}),
    )


class ReportForm(forms.Form):
    reason = forms.ChoiceField(
        label=_("What is wrong?"), choices=Report.Reason, widget=forms.RadioSelect
    )
    text = forms.CharField(
        label=_("Tell the moderator more"),
        max_length=2000,
        required=False,
        help_text=_("Needed only if you chose Something else."),
        widget=forms.Textarea(attrs={"rows": 5}),
    )

    def clean(self):
        data = super().clean()
        if data.get("reason") == Report.Reason.OTHER and not data.get("text"):
            self.add_error("text", _("Say what is wrong."))
        return data


class AppealForm(forms.Form):
    text = forms.CharField(
        label=_("Why should we end the suspension?"),
        max_length=2000,
        help_text=_("You can send one appeal, so include everything that matters."),
        widget=forms.Textarea(attrs={"rows": 6}),
    )


class ReasonForm(forms.Form):
    reason = forms.CharField(
        label=_("Reason"),
        max_length=500,
        help_text=_("The person reads this. Do not say who reported them."),
        widget=forms.Textarea(attrs={"rows": 4}),
    )


class DecideForm(ReasonForm):
    hide_it = forms.BooleanField(required=False)
    measure = forms.ChoiceField(
        label=_("About the person"), required=False, widget=forms.RadioSelect
    )

    field_order = ["hide_it", "measure", "reason"]

    def __init__(self, *args, report, moderator, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["measure"].choices = [
            ("", _("Do nothing")),
            *services.measures_for(moderator, report.person),
        ]
        self.fields["reason"].help_text = _(
            "If you hide something or act on the person, they read this. Do not say who reported "
            "them."
        )
        target = report.target
        if target is None or getattr(target, "hidden_at", None):
            del self.fields["hide_it"]
        else:
            self.fields["hide_it"].label = HIDE_LABELS[report.kind]


class DecideAppealForm(ReasonForm):
    decision = forms.ChoiceField(
        label=_("Decision"),
        choices=[
            ("accept", _("End the suspension now")),
            ("refuse", _("Keep the suspension")),
        ],
        widget=forms.RadioSelect,
    )

    field_order = ["decision", "reason"]


class ActForm(ReasonForm):
    """Act on a person without a report, for example after a dispute."""

    measure = forms.ChoiceField(label=_("Action"), widget=forms.RadioSelect)

    field_order = ["measure", "reason"]

    LIFT = "lift"

    def __init__(self, *args, person, moderator, **kwargs):
        super().__init__(*args, **kwargs)
        choices = services.measures_for(moderator, person)
        if person.is_suspended and services.may_suspend(moderator, person):
            choices.insert(0, (self.LIFT, _("End the suspension now")))
        self.fields["measure"].choices = choices
        self.fields["reason"].help_text = _("The person reads this.")
