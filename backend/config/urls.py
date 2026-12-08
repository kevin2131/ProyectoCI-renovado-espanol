import time
import uuid
from datetime import datetime, timezone

from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import path

from config.vistas_autenticacion import session_login, session_logout, estado_sesion
from config.vistas_cuentas import (
    aceptar_invitacion_cuenta,
    confirmar_restauracion_contrasena,
    crear_invitacion_cuenta,
    gestionar_credencial_llm,
    listar_modelos_credencial_llm,
    gestionar_perfil_usuario,
    registrar_cuenta,
    revocar_invitacion_cuenta,
    solicitar_restauracion_contrasena,
    verificar_invitacion_cuenta,
)

from config.api import api


_INSTANCE_ID = uuid.uuid4().hex
_INSTANCE_STARTED_AT = datetime.now(timezone.utc)
_INSTANCE_START_MONOTONIC = time.monotonic()


def health(request):
    try:
        with connection.cursor() as cursor_local:
            cursor_local.execute("SELECT 1")
            cursor_local.fetchone()
    except Exception:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({
        "status": "ok",
        "instance_id": _INSTANCE_ID,
        "started_at": _INSTANCE_STARTED_AT.isoformat(),
        "uptime_seconds": max(0, int(time.monotonic() - _INSTANCE_START_MONOTONIC)),
    })

urlpatterns = [
    path("health/", health),
    path("api/v1/health/", health),
    path("api/v1/auth/session/", estado_sesion),
    path("api/v1/auth/login/", session_login),
    path("api/v1/auth/register/", registrar_cuenta),
    path("api/v1/auth/profile/", gestionar_perfil_usuario),
    path("api/v1/auth/llm-key/", gestionar_credencial_llm),
    path("api/v1/auth/llm-key/models", listar_modelos_credencial_llm),
    path("api/v1/auth/logout/", session_logout),
    path("api/v1/auth/invitaciones/", crear_invitacion_cuenta),
    path("api/v1/auth/invitaciones/<int:invitacion_id>/revocar/", revocar_invitacion_cuenta),
    path("api/v1/auth/invitaciones/verificar/", verificar_invitacion_cuenta),
    path("api/v1/auth/invitaciones/aceptar/", aceptar_invitacion_cuenta),
    path("api/v1/auth/recuperacion/solicitar/", solicitar_restauracion_contrasena),
    path("api/v1/auth/recuperacion/confirmar/", confirmar_restauracion_contrasena),
    path("admin/", admin.site.urls),
    path("api/v1/", api.urls),
]
