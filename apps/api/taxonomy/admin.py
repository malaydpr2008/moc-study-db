from django.contrib import admin

from .models import Tag, TaxonomyNode


@admin.register(TaxonomyNode)
class TaxonomyNodeAdmin(admin.ModelAdmin):
    list_display = ("code", "kind", "slug", "name_en", "name_hi", "parent", "sort_order", "is_active")
    list_filter = ("kind", "is_active")
    search_fields = ("code", "slug", "name_en", "name_hi")
    ordering = ("sort_order", "name_en")


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ("slug", "name_en", "name_hi", "category", "is_active")
    list_filter = ("category", "is_active")
    search_fields = ("slug", "name_en", "name_hi")
    ordering = ("category", "slug")
