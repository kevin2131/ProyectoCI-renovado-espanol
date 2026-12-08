"""Contadores compartidos para limitar solicitudes de recuperación."""

from django.db import models


class LimiteSolicitudRecuperacion(models.Model):
    """Conserva claves HMAC y contadores por ventana, sin correo ni IP en claro."""

    clave_hash = models.CharField(max_length=64, primary_key=True, verbose_name="Clave anonimizada")
    ventana_inicio = models.DateTimeField(verbose_name="Inicio de la ventana")
    solicitudes = models.PositiveIntegerField(default=0, verbose_name="Solicitudes en la ventana")

    class Meta:
        db_table = "limite_solicitud_recuperacion"
        indexes = [models.Index(fields=["ventana_inicio"], name="recup_lim_ventana_idx")]

    def __str__(self):
        return "Contador de solicitudes de recuperación"
