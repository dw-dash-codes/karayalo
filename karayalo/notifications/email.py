from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse

from karayalo.community.models import Community


def absolute_url(name, *args):
    return settings.SITE_URL.rstrip("/") + reverse(name, args=args)


def send_template(person, template, **context):
    """Send notifications/<template>.txt. The first line is the subject."""
    context |= {"person": person, "community": Community.load()}
    text = render_to_string(f"notifications/{template}.txt", context).strip()
    subject, _separator, body = text.partition("\n")
    # Names and titles are typed by people, and a line break in a subject stops the email.
    subject = " ".join(subject.split())
    send_mail(subject, body.strip() + "\n", None, [person.email])
