"""Invitaciones de un solo uso para crear cuentas verificadas."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


class InvitacionCuenta(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        ACEPTADA = "ACEPTADA", "Aceptada"
        REVOCADA = "REVOCADA", "Revocada"
        EXPIRADA = "EXPIRADA", "Expirada"

    correo = models.EmailField(max_length=254, verbose_name="Correo")
    hash_token = models.CharField(max_length=64, unique=True, verbose_name="Hash del token")
    invitada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="invitaciones_cuenta_enviadas",
        verbose_name="Invitada por",
    )
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.PENDIENTE)
    creada_en = models.DateTimeField(auto_now_add=True, verbose_name="Creada el")
    expira_en = models.DateTimeField(verbose_name="Expira el")
    aceptada_en = models.DateTimeField(null=True, blank=True, verbose_name="Aceptada el")
    revocada_en = models.DateTimeField(null=True, blank=True, verbose_name="Revocada el")

    class Meta:
        db_table = "invitacion_cuenta"
        ordering = ("-creada_en",)
        indexes = [
            models.Index(fields=["estado", "expira_en"], name="cuenta_invite_estado_exp_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                Lower("correo"),
                condition=Q(estado="PENDIENTE"),
                name="cuenta_invite_correo_pendiente_unq",
            ),
        ]

    @property
    def estado_entrega(self):
        from thesis.models import CorreoOutbox

        try:
            return self.correo_outbox.get_estado_display()
        except CorreoOutbox.DoesNotExist:
            # Las invitaciones migradas de antes del outbox pueden no tener evento.
            return "Sin correo en cola"

    def __str__(self):
        return f"{self.correo} ({self.get_estado_display()})"
