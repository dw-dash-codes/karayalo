from django.contrib import admin

from .models import Category, CategoryQuestion, Listing


class QuestionInline(admin.TabularInline):
    model = CategoryQuestion
    extra = 0


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "position", "is_active"]
    list_editable = ["position", "is_active"]
    prepopulated_fields = {"slug": ["name"]}
    inlines = [QuestionInline]


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    """Read only. Moderators hide items at /moderation/, where every action is recorded."""

    list_display = ["title", "owner", "category", "status", "hidden_at", "published_at"]
    list_filter = ["status", "category"]
    search_fields = ["title", "owner__display_name"]
    list_select_related = ["owner", "category"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
