"""Outbox durable para notificaciones de cuenta."""

import uuid

from django.db import models


class CorreoOutbox(models.Model):
    """Solicitud persistida de correo, procesada fuera de la petición HTTP."""

    class Estado(models.TextChoices):
        PENDIENTE = "PENDING", "Pendiente"
        EN_PROCESO = "PROCESSING", "En proceso"
        ENVIADO = "SENT", "Aceptado por backend"
        OMITIDO = "SKIPPED", "Omitido"
        FALLIDO = "FAILED", "Fallido"
        CANCELADO = "CANCELLED", "Cancelado"

    class Tipo(models.TextChoices):
        RECUPERACION = "PASSWORD_RESET", "Recuperación de contraseña"
        INVITACION = "INVITATION", "Invitación de cuenta"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    destinatario = models.EmailField(max_length=254, blank=True)
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.RECUPERACION)
    invitacion = models.OneToOneField(
        "thesis.InvitacionCuenta",
        on_delete=models.PROTECT,
        related_name="correo_outbox",
        null=True,
        blank=True,
    )
    token_cifrado = models.TextField(blank=True, default="")
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.PENDIENTE)
    intentos = models.PositiveSmallIntegerField(default=0)
    disponible_en = models.DateTimeField()
    lease_token = models.UUIDField(null=True, blank=True)
    lease_expira_en = models.DateTimeField(null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)
    enviado_en = models.DateTimeField(null=True, blank=True)
    codigo_error = models.CharField(max_length=32, blank=True, default="")

    class Meta:
        db_table = "correo_outbox"
        indexes = [
            models.Index(fields=["estado", "disponible_en"], name="correo_outbox_pend_idx"),
            models.Index(fields=["estado", "lease_expira_en"], name="correo_outbox_lease_idx"),
        ]

    def __str__(self):
        return f"Correo outbox {self.pk} ({self.estado})"
