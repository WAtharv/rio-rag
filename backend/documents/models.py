"""Database models for uploaded documents and indexing metadata."""
import os
import uuid
from pathlib import Path

from django.conf import settings
from django.db import models


def document_upload_path(instance: "Document", filename: str) -> str:
    """Store uploaded files isolated by owner under media/documents/<owner_id>/<uuid><ext>."""
    ext = Path(filename).suffix.lower()
    owner_segment = str(instance.owner_id) if instance.owner_id else "unassigned"
    return os.path.join("documents", owner_segment, f"{instance.id}{ext}")


class Document(models.Model):
    """Metadata and indexing state for an uploaded document (no raw content stored)."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        INDEXED = "indexed", "Indexed"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="documents",
        null=True,
        blank=True,
        db_index=True,
    )
    original_filename = models.CharField(max_length=255)
    file = models.FileField(upload_to=document_upload_path)
    file_type = models.CharField(max_length=10)
    file_size = models.PositiveBigIntegerField(default=0)
    file_hash = models.CharField(max_length=64, db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    page_count = models.PositiveIntegerField(null=True, blank=True)
    chunk_count = models.PositiveIntegerField(default=0)
    embedding_model = models.CharField(max_length=100, blank=True, default="")
    chunk_size_used = models.PositiveIntegerField(null=True, blank=True)
    chunk_overlap_used = models.PositiveIntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    indexed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.original_filename} ({self.status})"

    @property
    def human_file_size(self) -> str:
        size = float(self.file_size or 0)
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024.0 or unit == "GB":
                return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
            size /= 1024.0
        return f"{self.file_size} B"

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "filename": self.original_filename,
            "file_type": self.file_type,
            "file_size": self.file_size,
            "human_file_size": self.human_file_size,
            "file_hash": self.file_hash,
            "status": self.status,
            "status_label": self.get_status_display(),
            "page_count": self.page_count,
            "chunk_count": self.chunk_count,
            "embedding_model": self.embedding_model,
            "chunk_size_used": self.chunk_size_used,
            "chunk_overlap_used": self.chunk_overlap_used,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat(),
            "indexed_at": self.indexed_at.isoformat() if self.indexed_at else None,
        }
