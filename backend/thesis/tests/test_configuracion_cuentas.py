"""Comprobaciones de arranque para el contrato público de correo y enlaces."""

import os
import subprocess
import sys
from pathlib import Path

import yaml


_RAIZ_PROYECTO = Path(__file__).resolve().parents[3]


def _importar_configuracion(variables):
    entorno = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(_RAIZ_PROYECTO / "backend"),
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    entorno.update(variables)
    return subprocess.run(
        [sys.executable, "-c", "import config.settings as s; print(s.EMAIL_BACKEND)"],
        cwd=_RAIZ_PROYECTO,
        env=entorno,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )


def _configuracion_produccion(**ajustes):
    configuracion = {
        "DJANGO_DEBUG": "0",
        "DJANGO_SECRET_KEY": "secreto-sintetico-solo-para-pruebas",
        "TESISMCP_URL_APLICACION": "https://tesis.example.edu",
        "TESISMCP_EMAIL_HOST": "smtp.example.edu",
        "TESISMCP_EMAIL_PORT": "587",
        "TESISMCP_EMAIL_USE_TLS": "1",
        "TESISMCP_EMAIL_USE_SSL": "0",
        "TESISMCP_EMAIL_USER": "cuentas@example.edu",
        "TESISMCP_EMAIL_PASSWORD": "secreto-sintetico-solo-para-pruebas",
        "TESISMCP_EMAIL_FROM": "TesisMCP <no-responder@example.edu>",
        "TESISMCP_EMAIL_TIMEOUT": "10",
    }
    configuracion.update(ajustes)
    return configuracion


def test_compose_entrega_configuracion_de_url_y_correo_a_los_workers():
    compose = yaml.safe_load((_RAIZ_PROYECTO / "compose.yaml").read_text(encoding="utf-8"))
    servicios = compose["services"]
    claves_compartidas = {
        "DJANGO_DEBUG",
        "DJANGO_SECRET_KEY",
        "TESISMCP_URL_APLICACION",
        "TESISMCP_EMAIL_HOST",
        "TESISMCP_EMAIL_PORT",
        "TESISMCP_EMAIL_USE_TLS",
        "TESISMCP_EMAIL_USE_SSL",
        "TESISMCP_EMAIL_FROM",
        "TESISMCP_EMAIL_TIMEOUT",
    }
    entorno_web = servicios["web"]["environment"]
    assert {"TESISMCP_EMAIL_USER", "TESISMCP_EMAIL_PASSWORD"} <= entorno_web.keys()

    for nombre in ("worker", "ai_worker"):
        entorno_worker = servicios[nombre]["environment"]
        assert claves_compartidas <= entorno_worker.keys()
        assert "TESISMCP_EMAIL_USER" not in entorno_worker
        assert "TESISMCP_EMAIL_PASSWORD" not in entorno_worker
        assert {clave: entorno_worker[clave] for clave in claves_compartidas} == {
            clave: entorno_web[clave] for clave in claves_compartidas
        }


def test_produccion_rechaza_url_local():
    resultado = _importar_configuracion({
        **_configuracion_produccion(
            TESISMCP_URL_APLICACION="http://127.0.0.1:8444",
            TESISMCP_EMAIL_HOST="mailpit",
            TESISMCP_EMAIL_USE_TLS="0",
            TESISMCP_EMAIL_USER="",
            TESISMCP_EMAIL_PASSWORD="",
        ),
        # Variable heredada del contrato previo; ya no debe seleccionar backend.
        "TESISMCP_CORREO_BACKEND": "django.core.mail.backends.console.EmailBackend",
    })

    assert resultado.returncode != 0
    assert "TESISMCP_URL_APLICACION" in resultado.stderr


def test_backend_consola_heredado_no_puede_sustituir_smtp_en_produccion():
    resultado = _importar_configuracion({
        **_configuracion_produccion(),
        "TESISMCP_CORREO_BACKEND": "django.core.mail.backends.console.EmailBackend",
    })

    assert resultado.returncode == 0, resultado.stderr
    assert resultado.stdout.strip() == "django.core.mail.backends.smtp.EmailBackend"


def test_produccion_rechaza_smtp_local_o_sin_tls():
    resultado = _importar_configuracion(_configuracion_produccion(
        TESISMCP_EMAIL_HOST="mailpit",
        TESISMCP_EMAIL_USE_TLS="0",
        TESISMCP_EMAIL_USER="",
        TESISMCP_EMAIL_PASSWORD="",
    ))

    assert resultado.returncode != 0
    assert "SMTP" in resultado.stderr


def test_produccion_acepta_url_https_y_smtp_autenticado_con_tls():
    resultado = _importar_configuracion(_configuracion_produccion())

    assert resultado.returncode == 0, resultado.stderr
    assert resultado.stdout.strip() == "django.core.mail.backends.smtp.EmailBackend"


def test_desarrollo_local_usa_smtp_para_mailpit_y_permite_http_local():
    resultado = _importar_configuracion({
        "DJANGO_DEBUG": "1",
        "TESISMCP_URL_APLICACION": "http://127.0.0.1:8444",
        "TESISMCP_EMAIL_HOST": "mailpit",
        "TESISMCP_EMAIL_PORT": "1025",
        "TESISMCP_EMAIL_USE_TLS": "0",
        "TESISMCP_EMAIL_USE_SSL": "0",
        "TESISMCP_EMAIL_USER": "",
        "TESISMCP_EMAIL_PASSWORD": "",
        "TESISMCP_EMAIL_FROM": "TesisMCP <no-responder@localhost>",
    })

    assert resultado.returncode == 0, resultado.stderr
    assert resultado.stdout.strip() == "django.core.mail.backends.smtp.EmailBackend"
