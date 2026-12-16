from django.contrib import admin

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = (
        "original_filename",
        "file_type",
        "status",
        "chunk_count",
        "page_count",
        "embedding_model",
        "created_at",
    )
    list_filter = ("status", "file_type")
    search_fields = ("original_filename", "file_hash")
    readonly_fields = ("id", "file_hash", "created_at", "updated_at", "indexed_at")
