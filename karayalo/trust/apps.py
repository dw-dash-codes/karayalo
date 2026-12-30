from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class TrustConfig(AppConfig):
    name = "karayalo.trust"
    verbose_name = _("Trust")

    def ready(self):
        from . import jobs  # noqa: F401
