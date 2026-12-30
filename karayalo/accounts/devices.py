"""Tell people when their account is opened in a browser it has not been used in before."""

import secrets

from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from karayalo.notifications.email import absolute_url, send_template
from karayalo.notifications.jobs import enqueue, handles

from .models import KnownDevice, User
from .templatetags.devices import device_name

COOKIE = "device"
ONE_YEAR = 60 * 60 * 24 * 365


@receiver(user_logged_in)
def check_device(sender, request, user, **kwargs):
    if request is None:
        return
    token = request.get_signed_cookie(COOKIE, default=None) or secrets.token_urlsafe(32)
    is_first = not user.known_devices.exists()
    _device, is_new = KnownDevice.objects.get_or_create(user=user, token=token)
    request.new_device_token = token
    if is_new and not is_first:
        device = device_name(request.headers.get("user-agent", ""))
        enqueue("email_new_device", user_id=user.pk, device=device)


class DeviceCookieMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if token := getattr(request, "new_device_token", None):
            response.set_signed_cookie(
                COOKIE,
                token,
                max_age=ONE_YEAR,
                httponly=True,
                secure=request.is_secure(),
                samesite="Lax",
            )
        return response


@handles("email_new_device")
def email_new_device(user_id, device):
    if user := User.objects.filter(pk=user_id, is_active=True).first():
        sessions_url = absolute_url("usersessions_list")
        send_template(user, "new_device", device=device, sessions_url=sessions_url)
