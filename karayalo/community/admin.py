from django.contrib import admin
from django.shortcuts import redirect
from django.utils.translation import gettext_lazy as _

from .models import Community


@admin.register(Community)
class CommunityAdmin(admin.ModelAdmin):
    fieldsets = [
        (None, {"fields": ["name", "area_name", "contact_email", "notice"]}),
        (_("Joining"), {"fields": ["signup_mode", "allowed_email_domains", "domain_badge"]}),
        (
            _("Place and money"),
            {
                "fields": [
                    "country",
                    "time_zone",
                    ("currency", "currency_label"),
                    "example_daily_price",
                    ("map_latitude", "map_longitude"),
                    "search_radius_km",
                ]
            },
        ),
        (_("Rules"), {"fields": ["banned_items"]}),
        (
            _("Limits for new accounts"),
            {"fields": ["new_account_days", "new_account_listings", "new_account_requests"]},
        ),
        (_("Legal pages"), {"fields": ["terms_url", "privacy_url"]}),
    ]

    def changelist_view(self, request, extra_context=None):
        return redirect("admin:community_community_change", Community.load().pk)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
