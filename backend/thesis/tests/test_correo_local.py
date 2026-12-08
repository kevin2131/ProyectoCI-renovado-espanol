import json

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings


def test_comando_verifica_correo_sintetico_capturado_por_mailpit(monkeypatch, capsys):
    datos_correo = {}

    def enviar(mensaje, fail_silently=False):
        datos_correo.update(asunto=mensaje.subject, destinatario=mensaje.to[0], cuerpo=mensaje.body)
        return 1

    class Respuesta:
        def __init__(self, contenido):
            self.contenido = contenido

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return self.contenido

    def abrir_url(url, timeout):
        if "/messages?" in url:
            contenido = json.dumps(
                {
                    "messages": [{"ID": "id-sintetico", "Subject": datos_correo["asunto"]}],
                }
            ).encode("utf-8")
            return Respuesta(contenido)
        original = (
            f"To: {datos_correo['destinatario']}\r\n"
            f"Subject: {datos_correo['asunto']}\r\n\r\n{datos_correo['cuerpo']}"
        )
        return Respuesta(original.encode("utf-8"))

    monkeypatch.setattr(
        "thesis.management.commands.probar_correo_local.EmailMessage.send",
        enviar,
    )
    monkeypatch.setattr("thesis.management.commands.probar_correo_local.urlopen", abrir_url)

    with override_settings(
        DEBUG=True,
        EMAIL_HOST="mailpit",
        EMAIL_PORT=1025,
        DEFAULT_FROM_EMAIL="TesisMCP <no-responder@localhost>",
    ):
        call_command("probar_correo_local")

    assert datos_correo["destinatario"] == "prueba@ejemplo.test"
    assert "SMTP local verificado" in capsys.readouterr().out


def test_comando_no_envia_correo_fuera_de_debug(monkeypatch):
    monkeypatch.setattr(
        "thesis.management.commands.probar_correo_local.EmailMessage.send",
        lambda *args, **kwargs: pytest.fail("No debe enviar fuera de DEBUG"),
    )

    with override_settings(DEBUG=False, EMAIL_HOST="mailpit", EMAIL_PORT=1025):
        with pytest.raises(CommandError, match="DJANGO_DEBUG=1"):
            call_command("probar_correo_local")
