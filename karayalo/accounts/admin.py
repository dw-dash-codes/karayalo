from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from allauth.usersessions.models import UserSession
from django.contrib import admin
from django.contrib.auth.models import Group
from django.utils.translation import gettext_lazy as _

from .models import User

# Sign-in records hold secrets and are managed by each person on their own account page.
for model in (Group, EmailAddress, Authenticator, UserSession):
    admin.site.unregister(model)


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = [
        "display_name",
        "email",
        "area",
        "date_joined",
        "is_approved",
        "suspended_until",
    ]
    list_filter = [
        ("approved_at", admin.EmptyFieldListFilter),
        ("suspended_at", admin.EmptyFieldListFilter),
        "is_active",
        "is_staff",
    ]
    search_fields = ["display_name", "email"]
    ordering = ["-date_joined"]
    actions = ["approve"]
    fields = [
        "display_name",
        "email",
        "area",
        "about",
        "date_joined",
        "adult_confirmed_at",
        "approved_at",
        "suspended_at",
        "suspended_until",
        "suspension_reason",
        "is_staff",
        "is_superuser",
    ]
    # Approving and suspending go through trust/services.py, which records every action.
    readonly_fields = [
        "email",
        "date_joined",
        "adult_confirmed_at",
        "approved_at",
        "suspended_at",
        "suspended_until",
        "suspension_reason",
    ]

    @admin.display(boolean=True, description=_("approved"))
    def is_approved(self, person):
        return person.is_approved

    @admin.action(description=_("Approve selected people"), permissions=["change"])
    def approve(self, request, queryset):
        from karayalo.trust.services import approve

        waiting = queryset.filter(approved_at=None, is_active=True).exclude(pk=request.user.pk)
        count = len([approve(person, request.user) for person in waiting])
        self.message_user(request, _("Approved: %(count)d") % {"count": count})

    def get_readonly_fields(self, request, obj=None):
        """Only a full operator may grant or remove staff access."""
        fields = super().get_readonly_fields(request, obj)
        if not request.user.is_superuser:
            fields = [*fields, "is_staff", "is_superuser"]
        return fields

    def has_change_permission(self, request, obj=None):
        allowed = super().has_change_permission(request, obj)
        if obj and obj.is_superuser and not request.user.is_superuser:
            return False
        if obj and obj.deleted_at:
            return False
        return allowed

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
