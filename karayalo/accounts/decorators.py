from functools import wraps

from allauth.account.decorators import verified_email_required
from allauth.mfa.utils import is_mfa_enabled
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render


def member_required(view):
    """Signed in, with a confirmed email, approved to join, and neither suspended nor leaving."""

    @wraps(view)
    def check(request, *args, **kwargs):
        if not request.user.is_approved:
            return render(request, "accounts/waiting.html", status=403)
        if request.user.is_suspended:
            return redirect("trust:suspended")
        if request.user.deletion_requested_at:
            return render(request, "accounts/leaving.html", status=403)
        return view(request, *args, **kwargs)

    return verified_email_required(check)


def is_moderator(person):
    return person.is_staff and not person.is_suspended and is_mfa_enabled(person)


def moderator_required(view):
    """Staff with two-factor sign-in. Nobody else learns that the page exists."""

    @wraps(view)
    def check(request, *args, **kwargs):
        if not request.user.is_staff or request.user.is_suspended:
            raise Http404
        if not is_moderator(request.user):
            return redirect("mfa_activate_totp")
        return view(request, *args, **kwargs)

    return login_required(check)
