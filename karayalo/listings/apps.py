from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class ListingsConfig(AppConfig):
    name = "karayalo.listings"
    verbose_name = _("Listings")

    def ready(self):
        from . import jobs, signals  # noqa: F401
