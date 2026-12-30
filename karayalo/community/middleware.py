import zoneinfo

from django.utils import timezone

from .models import Community, _current


class CommunityMiddleware:
    """Read the community settings once per page, and show times in its time zone."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        community = Community.load()
        token = _current.set(community)
        try:
            with timezone.override(zoneinfo.ZoneInfo(community.time_zone)):
                return self.get_response(request)
        finally:
            _current.reset(token)
