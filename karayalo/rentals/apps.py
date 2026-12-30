from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class RentalsConfig(AppConfig):
    name = "karayalo.rentals"
    verbose_name = _("Rentals")

    def ready(self):
        from . import jobs, signals  # noqa: F401
