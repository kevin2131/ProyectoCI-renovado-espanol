"""Trabajador acotado para procesar concurrentemente la cola de generación IA."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections, connection

from thesis.servicios.trabajos_ia import fallar_trabajos_ia_interrumpidos, ejecutar_siguiente_trabajo_ia


ID_BLOQUEO_TRABAJADOR_IA = 7721503202


class Command(BaseCommand):
    help = "Procesa generación IA y síntesis de lotes con concurrencia limitada y reclamos atómicos"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Procesa a lo sumo un trabajo y termina")
        parser.add_argument("--poll-interval", type=float, default=2.0)
        parser.add_argument(
            "--concurrency",
            type=int,
            default=1,
            help="Máximo de llamadas de IA simultáneas en este trabajador (predeterminado: 1)",
        )

    def handle(self, *args, **options):
        intervalo_espera = options["poll_interval"]
        concurrencia = options["concurrency"]
        maximo = getattr(settings, "TESISMCP_AI_WORKER_MAX_CONCURRENCY", 4)
        if intervalo_espera <= 0:
            raise CommandError("--poll-interval debe ser positivo")
        if maximo < 1:
            raise CommandError("TESISMCP_AI_WORKER_MAX_CONCURRENCY debe ser al menos 1")
        if concurrencia < 1 or concurrencia > maximo:
            raise CommandError(f"--concurrency debe estar entre 1 y {maximo}")
        if options["once"] and concurrencia != 1:
            raise CommandError("--once admite solo --concurrency 1 para conservar el límite de un trabajo")

        with connection.cursor() as cursor_bd:
            cursor_bd.execute("SELECT pg_try_advisory_lock(%s)", [ID_BLOQUEO_TRABAJADOR_IA])
            bloqueo_adquirido = cursor_bd.fetchone()[0]
        if not bloqueo_adquirido:
            raise CommandError("Ya existe un trabajador de IA activo")

        try:
            # El bloqueo asesorado de PostgreSQL garantiza que ningún trabajador anterior siga activo.
# Un trabajo RUNNING que quedó en la base de datos es ambiguo y se marca como fallido; nunca se reintenta automáticamente.
            cantidad_interrumpida = fallar_trabajos_ia_interrumpidos()
            if cantidad_interrumpida:
                self.stdout.write(f"Trabajos interrumpidos marcados FAILED: {cantidad_interrumpida}")

            if options["once"]:
                ejecutar_siguiente_trabajo_ia()
                return

            self.stdout.write(f"Trabajador IA iniciado con concurrencia máxima {concurrencia}")
            evento_detencion = threading.Event()

            def consumir_cola():
                close_old_connections()
                try:
                    while not evento_detencion.is_set():
                        close_old_connections()
                        try:
                            hubo_trabajo = ejecutar_siguiente_trabajo_ia()
                        finally:
                            close_old_connections()
                        if not hubo_trabajo:
                            evento_detencion.wait(intervalo_espera)
                finally:
                    close_old_connections()

            with ThreadPoolExecutor(max_workers=concurrencia, thread_name_prefix="tesismcp-ai") as grupo_trabajo:
                futuros = [grupo_trabajo.submit(consumir_cola) for _ in range(concurrencia)]
                try:
                    while not evento_detencion.is_set():
                        time.sleep(0.25)
                        for futuro in futuros:
                            if futuro.done():
                                evento_detencion.set()
                                error = futuro.exception()
                                if error:
                                    raise error
                                raise RuntimeError("Un consumidor de la cola IA terminó inesperadamente")
                except KeyboardInterrupt:
                    self.stdout.write("Deteniendo trabajadores de IA; se espera a que terminen los trabajos en curso")
                finally:
                    evento_detencion.set()
        finally:
            with connection.cursor() as cursor_bd:
                cursor_bd.execute("SELECT pg_advisory_unlock(%s)", [ID_BLOQUEO_TRABAJADOR_IA])
            close_old_connections()
