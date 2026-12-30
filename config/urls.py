from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import Http404
from django.urls import include, path
from django.views.generic import RedirectView

from karayalo.community.views import health, home


def not_available(request, rest=""):
    raise Http404


urlpatterns = [
    path("", home, name="home"),
    path("health/", health, name="health"),
    # Accounts have no passwords, so sign-in always starts with an emailed code.
    path(
        "accounts/login/",
        RedirectView.as_view(pattern_name="account_request_login_code", query_string=True),
    ),
    path("accounts/password/<path:rest>", not_available),
    path("accounts/", include("allauth.urls")),
    path("", include("karayalo.accounts.urls")),
    path("", include("karayalo.listings.urls")),
    path("", include("karayalo.rentals.urls")),
    path("", include("karayalo.trust.urls")),
    path("admin/", admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
