from django.conf import settings

from .models import Community


def community(request):
    return {
        "community": Community.load(),
        "source_code_url": settings.SOURCE_CODE_URL,
    }
