"""Elimina claves HMAC de recuperación cuya ventana ya perdió vigencia."""

from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from thesis.models import LimiteSolicitudRecuperacion


class Command(BaseCommand):
    help = "Elimina los contadores vencidos de solicitudes de recuperación de cuentas."

    def handle(self, *args, **options):
        antiguedad_minima = timedelta(minutes=2 * settings.TESISMCP_RECUPERACION_VENTANA_MINUTOS)
        eliminadas, _ = LimiteSolicitudRecuperacion.objects.filter(
            ventana_inicio__lt=timezone.now() - antiguedad_minima,
        ).delete()
        self.stdout.write(self.style.SUCCESS(f"Contadores vencidos eliminados: {eliminadas}."))
