from django.contrib import admin

from .models import AuditEntry


@admin.register(AuditEntry)
class AuditEntryAdmin(admin.ModelAdmin):
    """The record of every moderator action. Nobody can change or delete a row here."""

    list_display = ["at", "actor", "action", "person", "target", "reason"]
    list_filter = ["action", "at"]
    search_fields = ["person__display_name", "actor__display_name", "reason"]
    list_select_related = ["actor", "person"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
