from allauth.account.adapter import DefaultAccountAdapter
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from karayalo.community.models import Community

from .models import BlockedAddress


class AccountAdapter(DefaultAccountAdapter):
    def clean_email(self, email):
        """Applies to joining and to changing address."""
        email = super().clean_email(email).lower()
        community = Community.load()
        if community.signup_mode == Community.SignupMode.DOMAIN and not community.recognises_email(
            email
        ):
            raise ValidationError(
                _("Use an email address ending in: %(domains)s."),
                params={"domains": ", ".join(community.allowed_email_domains.split())},
            )
        if BlockedAddress.covers(email):
            raise ValidationError(_("This address cannot be used here at the moment."))
        return email

    def send_mail(self, template_prefix, email, context):
        context["community"] = Community.load()
        super().send_mail(template_prefix, email, context)
