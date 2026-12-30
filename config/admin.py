from allauth.mfa.utils import is_mfa_enabled
from django.contrib.admin import AdminSite
from django.contrib.auth import REDIRECT_FIELD_NAME
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.utils.translation import gettext_lazy as _


class SecureAdminSite(AdminSite):
    """The admin site, open only to staff who use two-factor sign-in.

    Staff sign in through the normal page, which has rate limits and asks for the
    second factor whenever one is set up.
    """

    site_header = _("Karaya Lo admin")
    site_title = _("Karaya Lo admin")
    index_title = _("Run your community")

    def has_permission(self, request):
        allowed = super().has_permission(request) and not request.user.is_suspended
        return allowed and is_mfa_enabled(request.user)

    def login(self, request, extra_context=None):
        if not request.user.is_authenticated:
            target = request.GET.get(REDIRECT_FIELD_NAME) or request.get_full_path()
            return redirect_to_login(target, "account_login")
        if not request.user.is_staff or request.user.is_suspended:
            raise PermissionDenied
        if not is_mfa_enabled(request.user):
            return redirect("mfa_activate_totp")
        return redirect("admin:index")
