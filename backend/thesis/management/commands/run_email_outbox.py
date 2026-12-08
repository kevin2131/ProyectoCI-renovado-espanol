"""Procesa correos de cuenta con un consumidor PostgreSQL singleton."""

import time

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from thesis.servicios.correo_outbox import procesar_siguiente_correo


ID_BLOQUEO_TRABAJADOR_CORREO = 7721503203


class Command(BaseCommand):
    help = "Entrega correos de cuenta pendientes mediante outbox PostgreSQL durable"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Procesa a lo sumo un correo y termina")
        parser.add_argument("--poll-interval", type=float, default=2.0)

    def handle(self, *args, **options):
        intervalo = options["poll_interval"]
        if intervalo <= 0:
            raise CommandError("--poll-interval debe ser positivo")
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_try_advisory_lock(%s)", [ID_BLOQUEO_TRABAJADOR_CORREO])
            adquirido = cursor.fetchone()[0]
        if not adquirido:
            raise CommandError("Ya existe un trabajador de correo activo")
        try:
            while True:
                hubo_correo = procesar_siguiente_correo()
                if options["once"]:
                    break
                if not hubo_correo:
                    time.sleep(intervalo)
        except KeyboardInterrupt:
            self.stdout.write("Trabajador de correo detenido")
        finally:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [ID_BLOQUEO_TRABAJADOR_CORREO])
