"""Comprueba el envío SMTP local contra Mailpit usando datos sintéticos."""

import json
import os
import time
from urllib.error import URLError
from urllib.parse import urlencode, urlparse
from urllib.request import urlopen
from uuid import uuid4

from django.conf import settings
from django.core.mail import EmailMessage
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Envía y verifica un correo sintético en el Mailpit local."

    def add_arguments(self, parser):
        parser.add_argument(
            "--destinatario",
            default="prueba@ejemplo.test",
            help="Buzón sintético para la prueba; no se envía a destinatarios reales.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("La prueba SMTP local solo se permite con DJANGO_DEBUG=1.")
        if settings.EMAIL_HOST.lower() not in {"mailpit", "localhost", "127.0.0.1", "::1"}:
            raise CommandError("La prueba SMTP solo admite un servidor local o Mailpit.")
        if not options["destinatario"].endswith(".test"):
            raise CommandError("El destinatario de prueba debe terminar en .test.")

        identificador = uuid4().hex
        asunto = f"Prueba SMTP local TesisMCP {identificador}"
        cuerpo = f"Mensaje sintético de comprobación SMTP. Identificador: {identificador}"
        mensaje = EmailMessage(
            subject=asunto,
            body=cuerpo,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[options["destinatario"]],
        )
        if mensaje.send(fail_silently=False) != 1:
            raise CommandError("El backend de correo no confirmó el envío SMTP.")

        api_url = os.getenv("TESISMCP_MAILPIT_API_URL")
        if not api_url:
            servidor_api = "mailpit" if settings.EMAIL_HOST.lower() == "mailpit" else "127.0.0.1"
            api_url = f"http://{servidor_api}:8025/api/v1"
        api = urlparse(api_url)
        if api.scheme != "http" or api.hostname not in {"mailpit", "localhost", "127.0.0.1", "::1"}:
            raise CommandError("La API de Mailpit debe ser local y usar HTTP.")
        url_mensajes = f"{api_url.rstrip('/')}/messages?{urlencode({'start': 0, 'limit': 50})}"
        limite = time.monotonic() + 10
        correo_capturado = None

        while time.monotonic() < limite:
            try:
                with urlopen(url_mensajes, timeout=2) as respuesta:
                    resumen = json.load(respuesta)
            except (OSError, URLError, json.JSONDecodeError) as exc:
                raise CommandError(f"No se pudo consultar la API local de Mailpit: {exc}") from exc

            for elemento in resumen.get("messages", []):
                if elemento.get("Subject") == asunto:
                    correo_capturado = elemento
                    break
            if correo_capturado:
                break
            time.sleep(0.25)

        if not correo_capturado:
            raise CommandError("Mailpit no capturó el mensaje dentro del tiempo de espera.")

        url_original = f"{api_url.rstrip('/')}/message/{correo_capturado['ID']}/raw"
        try:
            with urlopen(url_original, timeout=2) as respuesta:
                contenido_original = respuesta.read().decode("utf-8", errors="replace")
        except (OSError, URLError) as exc:
            raise CommandError(f"No se pudo leer el mensaje capturado en Mailpit: {exc}") from exc

        if (
            options["destinatario"] not in contenido_original
            or identificador not in contenido_original
        ):
            raise CommandError(
                "El mensaje capturado no coincide con el destinatario o el identificador de prueba."
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"SMTP local verificado: Mailpit capturó el mensaje sintético para {options['destinatario']}."
            )
        )
