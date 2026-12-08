"""Sesiones de carga directa privadas a objetos compatibles con S3."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from .proyectos import Project


class SesionCargaArchivo(models.Model):
    class Purpose(models.TextChoices):
        SOURCE = "SOURCE", "Fuente documental"
        MANUSCRIPT = "MANUSCRIPT", "Manuscrito DOCX"
        DATASET = "DATASET", "Dataset"
        DATASET_VERSION = "DATASET_VERSION", "Versión de dataset"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Esperando PUT"
        PROCESSING = "PROCESSING", "Confirmando contenido"
        CONFIRMED = "CONFIRMED", "Archivo activado"
        FAILED = "FAILED", "Carga inválida"
        EXPIRED = "EXPIRED", "Sesión expirada"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="file_upload_sessions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="file_upload_sessions")
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    size_bytes = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64, blank=True, default="")
    metadata_json = models.JSONField(default=dict)
    staging_storage_key = models.CharField(max_length=500, unique=True, null=True, blank=True)
    final_storage_key = models.CharField(max_length=500, unique=True, null=True, blank=True)
    upload_url_expires_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    lease_token = models.UUIDField(null=True, blank=True)
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    result_json = models.JSONField(default=dict)
    error_code = models.CharField(max_length=40, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "file_upload_session"
        constraints = [
            models.CheckConstraint(condition=Q(size_bytes__gt=0), name="file_upload_size_positive_ck"),
            models.CheckConstraint(
                condition=Q(sha256="") | Q(sha256__regex=r"^[0-9a-f]{64}$"),
                name="file_upload_sha256_format_ck",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "expires_at"], name="file_upload_expiry_idx"),
            models.Index(fields=["project", "user", "created_at"], name="file_upload_actor_idx"),
        ]
