"""Limpia uploads expirados y objetos de staging tras expirar la URL PUT."""

from django.core.management.base import BaseCommand

from thesis.servicios.cargas_archivos import limpiar_sesiones_carga_expiradas


class Command(BaseCommand):
    help = "Elimina staging huérfano de sesiones de carga vencidas."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=200)

    def handle(self, *args, **options):
        if options["limit"] < 1 or options["limit"] > 5000:
            self.stderr.write("--limit debe estar entre 1 y 5000")
            return
        resultado = limpiar_sesiones_carga_expiradas(limite=options["limit"])
        self.stdout.write(self.style.SUCCESS(
            f"expired={resultado['expired']} deleted_objects={resultado['deleted_objects']}"
        ))
