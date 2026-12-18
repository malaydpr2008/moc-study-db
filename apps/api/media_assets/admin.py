from django.contrib import admin

from .models import MediaAsset


@admin.register(MediaAsset)
class MediaAssetAdmin(admin.ModelAdmin):
    list_display = ("sha256", "kind", "visibility", "mime_type", "size_bytes", "created_at")
    list_filter = ("kind", "visibility", "mime_type")
    search_fields = ("sha256", "storage_path", "alt_text_en", "alt_text_hi")
    readonly_fields = ("id", "created_at", "updated_at")
