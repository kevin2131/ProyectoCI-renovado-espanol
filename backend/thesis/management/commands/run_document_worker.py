"""Ejecuta trabajos documentales con leases independientes por trabajo."""

import time

from django.core.management.base import BaseCommand, CommandError
from thesis.models import DocumentJob
from thesis.servicios.trabajos_documentales import ejecutar_trabajo_documental


class Command(BaseCommand):
    help = "Procesa la cola PostgreSQL de trabajos documentales con leases por fila"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Procesa a lo sumo un trabajo y termina")
        parser.add_argument("--poll-interval", type=float, default=2.0)
        parser.add_argument("--job-id", help="Reclama un trabajo específico (ejecución bajo demanda)")
        parser.add_argument("--kind", action="append", choices=[kind for kind, _ in DocumentJob.Kind.choices],
                            help="Procesa solo estos tipos; se puede repetir")
        parser.add_argument("--lease-seconds", type=int, default=120)

    def handle(self, *args, **options):
        if options["poll_interval"] <= 0 or options["lease_seconds"] <= 0:
            raise CommandError("--poll-interval y --lease-seconds deben ser positivos")
        try:
            while True:
                hubo_trabajo = ejecutar_trabajo_documental(
                    job_id=options["job_id"], allowed_kinds=options["kind"],
                    lease_seconds=options["lease_seconds"],
                )
                if options["once"]:
                    break
                if not hubo_trabajo:
                    time.sleep(options["poll_interval"])
                if options["job_id"]:
                    break
        except KeyboardInterrupt:
            self.stdout.write("Trabajador detenido")
