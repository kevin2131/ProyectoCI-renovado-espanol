"""Pruebas aisladas de invitación, correo y protección de intentos."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event
from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.db import close_old_connections, connection
from django.test import Client, RequestFactory, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from thesis.models import CorreoOutbox, InvitacionCuenta, LimiteSolicitudRecuperacion, ProjectParticipant
from thesis.servicios.proyectos import crear_proyecto


pytestmark = pytest.mark.django_db

_CONTRASENA_SEGURA = "Bastante-larga-72-estrella"


def _cliente_con_csrf(usuario=None):
    cliente = Client(enforce_csrf_checks=True)
    if usuario is not None:
        cliente.force_login(usuario)
    respuesta = cliente.get("/api/v1/auth/session/")
    assert respuesta.status_code == 200
    return cliente, respuesta.json()["csrf_token"]


def _crear_invitacion(cliente, token_csrf, correo="nueva@example.test"):
    return cliente.post(
        "/api/v1/auth/invitaciones/",
        data=json.dumps({"correo": correo}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )


def _token_enviado(mensaje):
    parametros = parse_qs(urlsplit(_enlace_enviado(mensaje)).fragment)
    assert set(parametros) == {"token"}
    return parametros["token"][0]


def _enlace_enviado(mensaje):
    coincidencia = re.search(r"https?://[^\s]+", mensaje)
    assert coincidencia
    return coincidencia.group(0)


@pytest.fixture
def administrador():
    return get_user_model().objects.create_user(
        email="admin@example.test",
        password="Admin-seguro-987-usuario",
        display_name="Administración",
        is_staff=True,
    )


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_invitacion_crea_cuenta_verificada_sin_permisos_de_proyecto(administrador):
    proyecto = crear_proyecto(administrador, "Tesis privada")
    cliente_admin, csrf_admin = _cliente_con_csrf(administrador)
    respuesta = _crear_invitacion(cliente_admin, csrf_admin, "Tesista@Example.Test")
    assert respuesta.status_code == 201
    assert "no-store" in respuesta["Cache-Control"]
    assert "token" not in respuesta.json()
    assert respuesta.json()["estado_entrega"] == CorreoOutbox.Estado.PENDIENTE
    assert mail.outbox == []
    evento = CorreoOutbox.objects.get(tipo=CorreoOutbox.Tipo.INVITACION)
    assert evento.estado == CorreoOutbox.Estado.PENDIENTE
    assert evento.token_cifrado
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    evento.refresh_from_db()
    assert evento.estado == CorreoOutbox.Estado.ENVIADO
    assert evento.token_cifrado == ""
    enlace = _enlace_enviado(mail.outbox[0].body)
    partes_enlace = urlsplit(enlace)
    assert partes_enlace.path == "/cuenta/aceptar-invitacion"
    assert partes_enlace.query == ""
    token = _token_enviado(mail.outbox[0].body)
    assert partes_enlace.fragment == f"token={token}"
    invitacion = InvitacionCuenta.objects.get(correo="tesista@example.test")
    assert token not in invitacion.hash_token
    assert invitacion.hash_token != token
    assert invitacion.estado_entrega == "Aceptado por backend"

    cliente, token_csrf = _cliente_con_csrf()
    validacion = cliente.post(
        "/api/v1/auth/invitaciones/verificar/",
        data=json.dumps({"token": token}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )
    assert validacion.status_code == 200
    assert validacion.json() == {"valida": True, "correo": "tesista@example.test"}
    aceptada = cliente.post(
        "/api/v1/auth/invitaciones/aceptar/",
        data=json.dumps({
            "token": token,
            "nombre_visible": "Tesista de prueba",
            "contrasena": _CONTRASENA_SEGURA,
        }),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )
    assert aceptada.status_code == 201
    nueva = get_user_model().objects.get(email="tesista@example.test")
    assert nueva.correo_verificado_en is not None
    assert nueva.is_active is True
    assert nueva.is_staff is False and nueva.is_superuser is False
    assert not ProjectParticipant.objects.filter(user=nueva).exists()
    assert invitacion.__class__.objects.get(pk=invitacion.pk).estado == InvitacionCuenta.Estado.ACEPTADA
    revocacion_aceptada = cliente_admin.post(
        f"/api/v1/auth/invitaciones/{invitacion.pk}/revocar/",
        HTTP_X_CSRFTOKEN=csrf_admin,
    )
    assert revocacion_aceptada.status_code == 409

    cliente.force_login(nueva)
    assert cliente.get("/api/v1/projects").json()["projects"] == []
    assert cliente.get(f"/api/v1/projects/{proyecto.id}").status_code == 404
    cliente.logout()
    token_csrf = cliente.get("/api/v1/auth/session/").json()["csrf_token"]
    reutilizada = cliente.post(
        "/api/v1/auth/invitaciones/aceptar/",
        data=json.dumps({
            "token": token,
            "nombre_visible": "Tesista de prueba",
            "contrasena": _CONTRASENA_SEGURA,
        }),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )
    assert reutilizada.status_code == 400


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_invitacion_expirada_no_se_puede_verificar_ni_aceptar(administrador):
    cliente_admin, csrf_admin = _cliente_con_csrf(administrador)
    assert _crear_invitacion(cliente_admin, csrf_admin).status_code == 201
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    token = _token_enviado(mail.outbox[0].body)
    invitacion = InvitacionCuenta.objects.get(correo="nueva@example.test")
    InvitacionCuenta.objects.filter(pk=invitacion.pk).update(expira_en=timezone.now() - timedelta(seconds=1))

    cliente, token_csrf = _cliente_con_csrf()
    verificacion = cliente.post(
        "/api/v1/auth/invitaciones/verificar/",
        data=json.dumps({"token": token}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )
    assert verificacion.status_code == 200 and verificacion.json() == {"valida": False}
    assert InvitacionCuenta.objects.get(pk=invitacion.pk).estado == InvitacionCuenta.Estado.EXPIRADA
    respuesta = cliente.post(
        "/api/v1/auth/invitaciones/aceptar/",
        data=json.dumps({
            "token": token,
            "nombre_visible": "Tesista",
            "contrasena": _CONTRASENA_SEGURA,
        }),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )
    assert respuesta.status_code == 400
    assert not get_user_model().objects.filter(email="nueva@example.test").exists()


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_reinvitar_revoca_el_enlace_anterior(administrador):
    cliente_admin, token_csrf = _cliente_con_csrf(administrador)
    assert _crear_invitacion(cliente_admin, token_csrf).status_code == 201
    invitacion_anterior = InvitacionCuenta.objects.get(correo="nueva@example.test")
    evento_anterior = CorreoOutbox.objects.get(invitacion=invitacion_anterior)
    assert _crear_invitacion(cliente_admin, token_csrf).status_code == 201
    invitacion_nueva = InvitacionCuenta.objects.get(
        correo="nueva@example.test",
        estado=InvitacionCuenta.Estado.PENDIENTE,
    )
    evento_anterior.refresh_from_db()
    assert evento_anterior.estado == CorreoOutbox.Estado.CANCELADO
    assert evento_anterior.token_cifrado == ""
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    token_nuevo = _token_enviado(mail.outbox[0].body)
    assert CorreoOutbox.objects.get(invitacion=invitacion_nueva).estado == CorreoOutbox.Estado.ENVIADO

    cliente, csrf = _cliente_con_csrf()
    verificacion_nueva = cliente.post(
        "/api/v1/auth/invitaciones/verificar/",
        data=json.dumps({"token": token_nuevo}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf,
    )
    assert verificacion_nueva.json() == {"valida": True, "correo": "nueva@example.test"}


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_revocacion_administrativa_cancela_correo_y_el_token_antes_del_worker(administrador):
    from thesis.servicios.correo_outbox import descifrar_token_invitacion

    cliente_admin, csrf_admin = _cliente_con_csrf(administrador)
    assert _crear_invitacion(cliente_admin, csrf_admin).status_code == 201
    invitacion = InvitacionCuenta.objects.get(correo="nueva@example.test")
    evento = CorreoOutbox.objects.get(invitacion=invitacion)
    token = descifrar_token_invitacion(evento.token_cifrado)

    respuesta = cliente_admin.post(
        f"/api/v1/auth/invitaciones/{invitacion.pk}/revocar/",
        HTTP_X_CSRFTOKEN=csrf_admin,
    )
    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "invitacion_id": str(invitacion.pk),
        "estado": InvitacionCuenta.Estado.REVOCADA,
        "estado_entrega": CorreoOutbox.Estado.CANCELADO,
    }
    repetir = cliente_admin.post(
        f"/api/v1/auth/invitaciones/{invitacion.pk}/revocar/",
        HTTP_X_CSRFTOKEN=csrf_admin,
    )
    assert repetir.status_code == 200
    assert repetir.json() == respuesta.json()
    evento.refresh_from_db()
    invitacion.refresh_from_db()
    assert invitacion.estado == InvitacionCuenta.Estado.REVOCADA
    assert evento.estado == CorreoOutbox.Estado.CANCELADO
    assert evento.token_cifrado == ""
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    assert mail.outbox == []

    cliente, csrf = _cliente_con_csrf()
    verificacion = cliente.post(
        "/api/v1/auth/invitaciones/verificar/",
        data=json.dumps({"token": token}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf,
    )
    assert verificacion.json() == {"valida": False}


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_reemplazo_persistido_no_depende_de_smtp_y_reintenta_en_worker(administrador, monkeypatch):
    cliente, token_csrf = _cliente_con_csrf(administrador)
    assert _crear_invitacion(cliente, token_csrf).status_code == 201
    invitacion_anterior = InvitacionCuenta.objects.get(correo="nueva@example.test")
    evento_anterior = CorreoOutbox.objects.get(invitacion=invitacion_anterior)

    def fallar_envio(*args, **kwargs):
        raise OSError("fallo SMTP sintético")

    from django.core.mail import EmailMessage

    monkeypatch.setattr(EmailMessage, "send", fallar_envio)
    respuesta = _crear_invitacion(cliente, token_csrf)

    assert respuesta.status_code == 201
    assert respuesta.json()["estado_entrega"] == CorreoOutbox.Estado.PENDIENTE
    assert mail.outbox == []
    invitacion_anterior.refresh_from_db()
    assert invitacion_anterior.estado == InvitacionCuenta.Estado.REVOCADA
    evento_anterior.refresh_from_db()
    assert evento_anterior.estado == CorreoOutbox.Estado.CANCELADO
    evento_nuevo = CorreoOutbox.objects.get(invitacion__estado=InvitacionCuenta.Estado.PENDIENTE)
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    evento_nuevo.refresh_from_db()
    assert evento_nuevo.estado == CorreoOutbox.Estado.PENDIENTE
    assert evento_nuevo.intentos == 1
    assert evento_nuevo.token_cifrado
    evento_nuevo.disponible_en = timezone.now() - timedelta(seconds=1)
    evento_nuevo.save(update_fields=["disponible_en"])
    monkeypatch.undo()
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    evento_nuevo.refresh_from_db()
    assert evento_nuevo.estado == CorreoOutbox.Estado.ENVIADO
    assert len(mail.outbox) == 1
    assert InvitacionCuenta.objects.filter(
        correo="nueva@example.test",
        estado=InvitacionCuenta.Estado.PENDIENTE,
    ).count() == 1

    cliente_publico, csrf_publico = _cliente_con_csrf()
    invitacion_nueva = InvitacionCuenta.objects.get(
        correo="nueva@example.test", estado=InvitacionCuenta.Estado.PENDIENTE,
    )
    token_nuevo = _token_enviado(mail.outbox[0].body)
    verificacion = cliente_publico.post(
        "/api/v1/auth/invitaciones/verificar/",
        data=json.dumps({"token": token_nuevo}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_publico,
    )
    assert verificacion.status_code == 200
    assert verificacion.json() == {"valida": True, "correo": invitacion_nueva.correo}


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_error_persistiendo_invitacion_responde_503_y_revierte_reemplazo(administrador, monkeypatch):
    from django.db import OperationalError

    cliente, token_csrf = _cliente_con_csrf(administrador)
    assert _crear_invitacion(cliente, token_csrf).status_code == 201
    anterior = InvitacionCuenta.objects.get(correo="nueva@example.test")
    evento_anterior = CorreoOutbox.objects.get(invitacion=anterior)

    def fallo_persistencia(*args, **kwargs):
        raise OperationalError("fallo sintético al guardar el outbox")

    monkeypatch.setattr(CorreoOutbox.objects, "create", fallo_persistencia)
    respuesta = _crear_invitacion(cliente, token_csrf)

    assert respuesta.status_code == 503
    assert "no-store" in respuesta["Cache-Control"]
    assert mail.outbox == []
    anterior.refresh_from_db()
    evento_anterior.refresh_from_db()
    assert anterior.estado == InvitacionCuenta.Estado.PENDIENTE
    assert evento_anterior.estado == CorreoOutbox.Estado.PENDIENTE
    assert InvitacionCuenta.objects.filter(correo=anterior.correo).count() == 1


@pytest.mark.django_db(transaction=True)
@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)
def test_admin_muestra_estado_de_entrega_y_token_no_se_persiste_en_claro(administrador):
    import hashlib
    from thesis.servicios.correo_outbox import descifrar_token_invitacion

    cliente, token_csrf = _cliente_con_csrf(administrador)
    respuesta = _crear_invitacion(cliente, token_csrf)
    assert respuesta.status_code == 201
    evento = CorreoOutbox.objects.get(tipo=CorreoOutbox.Tipo.INVITACION)
    token = descifrar_token_invitacion(evento.token_cifrado)
    invitacion = InvitacionCuenta.objects.get(pk=evento.invitacion_id)
    assert token not in evento.token_cifrado
    assert invitacion.hash_token == hashlib.sha256(token.encode("utf-8")).hexdigest()

    superusuario = get_user_model().objects.create_superuser(
        email="superadmin@example.test", password="Superadmin-seguro-538", display_name="Superadmin",
    )
    admin_web = Client()
    admin_web.force_login(superusuario)
    panel = admin_web.get("/admin/thesis/invitacioncuenta/")
    assert panel.status_code == 200
    assert b"nueva@example.test" in panel.content
    assert b"Pendiente" in panel.content


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_worker_recupera_caida_antes_smtp_con_mismo_token(administrador):
    from thesis.servicios.correo_outbox import _reclamar_correo, descifrar_token_invitacion

    cliente, token_csrf = _cliente_con_csrf(administrador)
    assert _crear_invitacion(cliente, token_csrf).status_code == 201
    evento = CorreoOutbox.objects.get(tipo=CorreoOutbox.Tipo.INVITACION)
    token_original = descifrar_token_invitacion(evento.token_cifrado)

    reclamo = _reclamar_correo()
    assert reclamo["id"] == evento.pk
    evento.refresh_from_db()
    assert evento.estado == CorreoOutbox.Estado.EN_PROCESO
    assert mail.outbox == []
    CorreoOutbox.objects.filter(pk=evento.pk).update(lease_expira_en=timezone.now() - timedelta(seconds=1))

    call_command("run_email_outbox", once=True, poll_interval=0.1)
    evento.refresh_from_db()
    assert evento.estado == CorreoOutbox.Estado.ENVIADO
    assert evento.intentos == 2
    assert _token_enviado(mail.outbox[0].body) == token_original


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_caida_despues_de_smtp_reintenta_enlace_idempotente(administrador, monkeypatch):
    from django.core.mail import EmailMessage
    from thesis.servicios.correo_outbox import descifrar_token_invitacion

    cliente, token_csrf = _cliente_con_csrf(administrador)
    assert _crear_invitacion(cliente, token_csrf).status_code == 201
    evento = CorreoOutbox.objects.get(tipo=CorreoOutbox.Tipo.INVITACION)
    token_original = descifrar_token_invitacion(evento.token_cifrado)
    envio_original = EmailMessage.send

    def aceptar_y_simular_caida(mensaje, *args, **kwargs):
        aceptados = envio_original(mensaje, *args, **kwargs)
        raise KeyboardInterrupt("caída sintética tras aceptación del SMTP")

    monkeypatch.setattr(EmailMessage, "send", aceptar_y_simular_caida)
    from thesis.servicios.correo_outbox import procesar_siguiente_correo

    with pytest.raises(KeyboardInterrupt):
        procesar_siguiente_correo()
    evento.refresh_from_db()
    assert evento.estado == CorreoOutbox.Estado.EN_PROCESO
    assert evento.token_cifrado
    assert len(mail.outbox) == 1

    CorreoOutbox.objects.filter(pk=evento.pk).update(lease_expira_en=timezone.now() - timedelta(seconds=1))
    monkeypatch.undo()
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    evento.refresh_from_db()
    assert evento.estado == CorreoOutbox.Estado.ENVIADO
    assert evento.intentos == 2
    assert len(mail.outbox) == 2
    assert [_token_enviado(mensaje.body) for mensaje in mail.outbox] == [token_original, token_original]


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_worker_no_entrega_invitacion_vencida_y_agota_intentos_sin_exponer_token(administrador, monkeypatch):
    from django.core.mail import EmailMessage

    cliente, token_csrf = _cliente_con_csrf(administrador)
    assert _crear_invitacion(cliente, token_csrf).status_code == 201
    evento = CorreoOutbox.objects.get(tipo=CorreoOutbox.Tipo.INVITACION)
    InvitacionCuenta.objects.filter(pk=evento.invitacion_id).update(expira_en=timezone.now() - timedelta(seconds=1))
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    evento.refresh_from_db()
    assert evento.estado == CorreoOutbox.Estado.CANCELADO
    assert evento.codigo_error == "INVITATION_EXPIRED"
    assert evento.token_cifrado == ""
    assert InvitacionCuenta.objects.get(pk=evento.invitacion_id).estado == InvitacionCuenta.Estado.EXPIRADA
    assert mail.outbox == []

    assert _crear_invitacion(cliente, token_csrf, "reintentos@example.test").status_code == 201
    agotado = CorreoOutbox.objects.get(invitacion__correo="reintentos@example.test")

    def fallar_envio(*args, **kwargs):
        raise OSError("fallo SMTP sintético")

    monkeypatch.setattr(EmailMessage, "send", fallar_envio)
    agotado.intentos = 4
    agotado.save(update_fields=["intentos"])
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    agotado.refresh_from_db()
    assert agotado.estado == CorreoOutbox.Estado.FALLIDO
    assert agotado.intentos == 5
    assert agotado.codigo_error == "SMTP_FAILURE"
    assert agotado.token_cifrado == ""
    assert mail.outbox == []


def test_sesion_administrativa_caducada_no_puede_invitar(administrador):
    cliente, token_csrf = _cliente_con_csrf(administrador)
    sesion = cliente.session
    sesion.set_expiry(-1)
    sesion.save()
    respuesta = _crear_invitacion(cliente, token_csrf)
    assert respuesta.status_code == 403
    assert mail.outbox == []


def test_endpoints_de_cuenta_rechazan_post_sin_csrf():
    cliente = Client(enforce_csrf_checks=True)
    respuestas = [
        cliente.post(
            "/api/v1/auth/invitaciones/verificar/",
            data=json.dumps({"token": "token-invalido"}),
            content_type="application/json",
        ),
        cliente.post("/api/v1/auth/invitaciones/123/revocar/"),
        cliente.post(
            "/api/v1/auth/invitaciones/aceptar/",
            data=json.dumps({
                "token": "token-invalido",
                "nombre_visible": "Tesista",
                "contrasena": _CONTRASENA_SEGURA,
            }),
            content_type="application/json",
        ),
        cliente.post(
            "/api/v1/auth/recuperacion/solicitar/",
            data=json.dumps({"correo": "nadie@example.test"}),
            content_type="application/json",
        ),
        cliente.post(
            "/api/v1/auth/recuperacion/confirmar/",
            data=json.dumps({"uid": "MQ", "token": "invalido", "contrasena": _CONTRASENA_SEGURA}),
            content_type="application/json",
        ),
    ]
    assert [respuesta.status_code for respuesta in respuestas] == [403, 403, 403, 403, 403]


def test_invitar_cuenta_requiere_sesion_administrativa_y_csrf():
    cliente = Client(enforce_csrf_checks=True)
    carga = json.dumps({"correo": "nueva@example.test"})
    assert cliente.post("/api/v1/auth/invitaciones/", data=carga, content_type="application/json").status_code == 403
    usuario = get_user_model().objects.create_user(email="tesista@example.test", password="pass", display_name="Tesista")
    cliente, token_csrf = _cliente_con_csrf(usuario)
    assert _crear_invitacion(cliente, token_csrf).status_code == 403
    cliente_admin, _ = _cliente_con_csrf(
        get_user_model().objects.create_user(
            email="admin@example.test", password="pass", display_name="Admin", is_staff=True,
        ),
    )
    assert cliente_admin.post("/api/v1/auth/invitaciones/", data=carga, content_type="application/json").status_code == 403


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_recuperacion_no_revela_si_el_correo_existe_y_verifica_cuenta_al_aceptarse():
    usuario = get_user_model().objects.create_user(
        email="legacy@example.test", password="Anterior-seguro-753", display_name="Cuenta anterior",
    )
    cliente, token_csrf = _cliente_con_csrf()
    respuestas = []
    consultas_por_correo = []
    for correo in ("nadie@example.test", usuario.email):
        with CaptureQueriesContext(connection) as consultas:
            respuestas.append(cliente.post(
                "/api/v1/auth/recuperacion/solicitar/",
                data=json.dumps({"correo": correo}),
                content_type="application/json",
                HTTP_X_CSRFTOKEN=token_csrf,
            ))
        consultas_por_correo.append([consulta["sql"] for consulta in consultas.captured_queries])
    assert [r.status_code for r in respuestas] == [200, 200]
    assert respuestas[0].json() == respuestas[1].json()
    assert all('"user"' not in sql for consultas in consultas_por_correo for sql in consultas)
    assert mail.outbox == []
    assert CorreoOutbox.objects.count() == 2
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    assert len(mail.outbox) == 1
    mensaje = mail.outbox[0].body
    partes_enlace = urlsplit(_enlace_enviado(mensaje))
    assert partes_enlace.path == "/cuenta/restablecer-contrasena"
    assert partes_enlace.query == ""
    parametros = parse_qs(partes_enlace.fragment)
    assert set(parametros) == {"uid", "token"}
    uid, token = parametros["uid"][0], parametros["token"][0]

    cliente, token_csrf = _cliente_con_csrf()
    confirmacion = cliente.post(
        "/api/v1/auth/recuperacion/confirmar/",
        data=json.dumps({"uid": uid, "token": token, "contrasena": _CONTRASENA_SEGURA}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )
    assert confirmacion.status_code == 200 and confirmacion.json() == {"actualizada": True}
    usuario.refresh_from_db()
    assert usuario.check_password(_CONTRASENA_SEGURA)
    assert usuario.correo_verificado_en is not None
    reutilizada = cliente.post(
        "/api/v1/auth/recuperacion/confirmar/",
        data=json.dumps({"uid": uid, "token": token, "contrasena": "Otra-segura-456"}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )
    assert reutilizada.status_code == 400

    cliente_login, csrf_login = _cliente_con_csrf()
    inicio = cliente_login.post(
        "/api/v1/auth/login/",
        data=json.dumps({"email": usuario.email, "password": _CONTRASENA_SEGURA}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf_login,
    )
    assert inicio.status_code == 200 and inicio.json()["authenticated"] is True

    eventos = list(CorreoOutbox.objects.order_by("creado_en"))
    assert {evento.estado for evento in eventos} == {
        CorreoOutbox.Estado.ENVIADO,
        CorreoOutbox.Estado.OMITIDO,
    }
    assert all(evento.destinatario == "" for evento in eventos)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
    TESISMCP_RECUPERACION_LIMITE_IP=20,
    TESISMCP_RECUPERACION_LIMITE_CORREO=1,
    TESISMCP_RECUPERACION_VENTANA_MINUTOS=60,
)
def test_recuperacion_limita_por_correo_normalizado_y_mantiene_respuesta_uniforme():
    usuario = get_user_model().objects.create_user(
        email="limite@example.test", password="Anterior-seguro-753", display_name="Cuenta límite",
    )
    cliente, token_csrf = _cliente_con_csrf()
    cargas = [
        {"correo": "  LIMITE@Example.Test  "},
        {"correo": usuario.email},
        {"correo": "inexistente@example.test"},
    ]
    respuestas = [
        cliente.post(
            "/api/v1/auth/recuperacion/solicitar/",
            data=json.dumps(carga),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token_csrf,
        )
        for carga in cargas
    ]

    assert [respuesta.status_code for respuesta in respuestas] == [200, 200, 200]
    assert respuestas[0].json() == respuestas[1].json() == respuestas[2].json()
    assert mail.outbox == []
    assert CorreoOutbox.objects.count() == 2
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    assert len(mail.outbox) == 1


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_correo_outbox_reintenta_fallo_smtp_y_no_duplica_evento_enviado(monkeypatch):
    usuario = get_user_model().objects.create_user(
        email="reintento@example.test", password="Anterior-seguro-753", display_name="Cuenta reintento",
    )
    cliente, token_csrf = _cliente_con_csrf()
    respuesta = cliente.post(
        "/api/v1/auth/recuperacion/solicitar/",
        data=json.dumps({"correo": usuario.email}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )
    assert respuesta.status_code == 200 and mail.outbox == []
    evento = CorreoOutbox.objects.get(destinatario=usuario.email)

    from django.core.mail import EmailMessage

    envio_original = EmailMessage.send

    def fallo_smtp(*args, **kwargs):
        raise OSError("SMTP no disponible")

    monkeypatch.setattr(EmailMessage, "send", fallo_smtp)
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    evento.refresh_from_db()
    assert evento.estado == CorreoOutbox.Estado.PENDIENTE
    assert evento.intentos == 1
    assert evento.codigo_error == "SMTP_FAILURE"
    assert evento.destinatario == usuario.email
    assert mail.outbox == []

    evento.disponible_en = timezone.now() - timedelta(seconds=1)
    evento.save(update_fields=["disponible_en"])
    monkeypatch.setattr(EmailMessage, "send", envio_original)
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    evento.refresh_from_db()
    assert evento.estado == CorreoOutbox.Estado.ENVIADO
    assert evento.intentos == 2
    assert evento.destinatario == ""
    assert len(mail.outbox) == 1

    call_command("run_email_outbox", once=True, poll_interval=0.1)
    evento.refresh_from_db()
    assert evento.intentos == 2
    assert len(mail.outbox) == 1


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_correo_outbox_recupera_lease_expirado_tras_reinicio_del_trabajador():
    usuario = get_user_model().objects.create_user(
        email="reinicio@example.test", password="Anterior-seguro-753", display_name="Cuenta reinicio",
    )
    cliente, token_csrf = _cliente_con_csrf()
    respuesta = cliente.post(
        "/api/v1/auth/recuperacion/solicitar/",
        data=json.dumps({"correo": usuario.email}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )
    assert respuesta.status_code == 200
    evento = CorreoOutbox.objects.get(destinatario=usuario.email)
    evento.estado = CorreoOutbox.Estado.EN_PROCESO
    evento.intentos = 1
    evento.lease_token = "d6d8a9e2-8285-4f4c-84d8-29989a1f49e2"
    evento.lease_expira_en = timezone.now() - timedelta(seconds=1)
    evento.save(update_fields=["estado", "intentos", "lease_token", "lease_expira_en"])

    # Un nuevo proceso ejecuta el mismo comando: el lease vencido hace
    # reclamable el evento abandonado por el proceso anterior.
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    evento.refresh_from_db()
    assert evento.estado == CorreoOutbox.Estado.ENVIADO
    assert evento.intentos == 2
    assert len(mail.outbox) == 1


@pytest.mark.django_db(transaction=True)
def test_correo_outbox_dos_reclamos_concurrentes_no_toman_el_mismo_evento():
    evento = CorreoOutbox.objects.create(
        destinatario="cola@example.test",
        disponible_en=timezone.now(),
    )
    barrera = Barrier(2)

    def reclamar():
        close_old_connections()
        try:
            barrera.wait(timeout=10)
            from thesis.servicios.correo_outbox import _reclamar_correo

            return _reclamar_correo()
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        reclamos = list(ejecutor.map(lambda _: reclamar(), range(2)))

    assert sum(reclamo is not None for reclamo in reclamos) == 1
    evento.refresh_from_db()
    assert evento.estado == CorreoOutbox.Estado.EN_PROCESO
    assert evento.intentos == 1


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
    TESISMCP_RECUPERACION_LIMITE_IP=1,
    TESISMCP_RECUPERACION_LIMITE_CORREO=20,
    TESISMCP_RECUPERACION_VENTANA_MINUTOS=60,
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)
def test_recuperacion_limita_por_ip_sin_alterar_login_ni_admin():
    usuario = get_user_model().objects.create_user(
        email="login-tras-limite@example.test",
        password=_CONTRASENA_SEGURA,
        display_name="Cuenta protegida",
    )
    cliente, token_csrf = _cliente_con_csrf()
    respuestas = [
        cliente.post(
            "/api/v1/auth/recuperacion/solicitar/",
            data=json.dumps({"correo": correo}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token_csrf,
            HTTP_X_FORWARDED_FOR=f"203.0.113.{indice + 10}",
        )
        for indice, correo in enumerate(("inexistente@example.test", usuario.email))
    ]

    assert [respuesta.status_code for respuesta in respuestas] == [200, 200]
    assert respuestas[0].json() == respuestas[1].json()
    assert mail.outbox == []
    assert cliente.get("/admin/").status_code == 302
    token_csrf = cliente.get("/api/v1/auth/session/").json()["csrf_token"]
    inicio = cliente.post(
        "/api/v1/auth/login/",
        data=json.dumps({"email": usuario.email, "password": _CONTRASENA_SEGURA}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )
    assert inicio.status_code == 200 and inicio.json()["authenticated"] is True

    usuario_admin = get_user_model().objects.create_user(
        email="admin-tras-limite@example.test",
        password=_CONTRASENA_SEGURA,
        display_name="Administración",
        is_staff=True,
    )
    cliente_admin = Client(enforce_csrf_checks=True)
    pagina_login = cliente_admin.get("/admin/login/")
    csrf_admin = pagina_login.cookies["csrftoken"].value
    acceso_admin = cliente_admin.post(
        "/admin/login/",
        data={
            "username": usuario_admin.email,
            "password": _CONTRASENA_SEGURA,
            "next": "/admin/",
        },
        HTTP_X_CSRFTOKEN=csrf_admin,
    )
    assert acceso_admin.status_code == 302
    assert acceso_admin["Location"].endswith("/admin/")


@pytest.mark.django_db(transaction=True)
@override_settings(
    TESISMCP_RECUPERACION_LIMITE_IP=3,
    TESISMCP_RECUPERACION_LIMITE_CORREO=20,
    TESISMCP_RECUPERACION_VENTANA_MINUTOS=60,
    AXES_IPWARE_PROXY_COUNT=0,
)
def test_limite_por_ip_se_serializa_entre_conexiones_de_base():
    from config.vistas_cuentas import _registrar_solicitud_recuperacion

    cantidad_solicitudes = 8
    barrera = Barrier(cantidad_solicitudes)

    def registrar(indice):
        close_old_connections()
        try:
            solicitud = RequestFactory().post(
                "/api/v1/auth/recuperacion/solicitar/",
                REMOTE_ADDR="198.51.100.45",
                HTTP_X_FORWARDED_FOR=f"203.0.113.{indice + 1}",
            )
            barrera.wait(timeout=10)
            return _registrar_solicitud_recuperacion(
                solicitud,
                f"persona-{indice}@example.test",
            )
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=cantidad_solicitudes) as ejecutor:
        resultados = list(ejecutor.map(registrar, range(cantidad_solicitudes)))

    assert sum(resultados) == 3
    hashes = list(LimiteSolicitudRecuperacion.objects.values_list("clave_hash", flat=True))
    # El contador IP y solo los tres correos admitidos generan filas; las
    # solicitudes rechazadas no pueden inflar la tabla con claves arbitrarias.
    assert len(hashes) == 4
    assert all(len(hash_clave) == 64 for hash_clave in hashes)
    assert all("persona-" not in hash_clave for hash_clave in hashes)


@pytest.mark.django_db(transaction=True)
@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_invitaciones_concurrentes_conservan_un_solo_enlace_pendiente(administrador):
    cantidad_solicitudes = 2
    barrera = Barrier(cantidad_solicitudes)

    def enviar_invitacion():
        close_old_connections()
        try:
            cliente, token_csrf = _cliente_con_csrf(administrador)
            barrera.wait(timeout=10)
            respuesta = _crear_invitacion(cliente, token_csrf, "concurrente@example.test")
            return respuesta.status_code
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=cantidad_solicitudes) as ejecutor:
        estados = list(ejecutor.map(lambda _: enviar_invitacion(), range(cantidad_solicitudes)))

    assert all(estado in {201, 409} for estado in estados)
    assert InvitacionCuenta.objects.filter(
        correo="concurrente@example.test",
        estado=InvitacionCuenta.Estado.PENDIENTE,
    ).count() == 1
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    assert len(mail.outbox) == 1
    assert CorreoOutbox.objects.filter(
        invitacion__correo="concurrente@example.test",
        estado=CorreoOutbox.Estado.ENVIADO,
    ).count() == 1


@pytest.mark.django_db(transaction=True)
@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_dos_workers_concurrentes_no_envian_dos_veces_el_mismo_correo(administrador):
    from thesis.servicios.correo_outbox import procesar_siguiente_correo

    cliente, token_csrf = _cliente_con_csrf(administrador)
    assert _crear_invitacion(cliente, token_csrf).status_code == 201
    barrera = Barrier(2)

    def procesar():
        close_old_connections()
        try:
            barrera.wait(timeout=10)
            return procesar_siguiente_correo()
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        resultados = list(ejecutor.map(lambda _: procesar(), range(2)))

    assert sorted(resultados) == [False, True]
    evento = CorreoOutbox.objects.get(tipo=CorreoOutbox.Tipo.INVITACION)
    assert evento.estado == CorreoOutbox.Estado.ENVIADO
    assert evento.intentos == 1
    assert len(mail.outbox) == 1


@pytest.mark.django_db(transaction=True)
@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    TESISMCP_URL_APLICACION="http://frontend.example.test",
)
def test_reemplazo_concurrente_espera_fin_de_smtp_antes_de_invalidar_enlace(administrador, monkeypatch):
    from django.core.mail import EmailMessage
    from thesis.servicios.correo_outbox import procesar_siguiente_correo

    cliente, token_csrf = _cliente_con_csrf(administrador)
    assert _crear_invitacion(cliente, token_csrf).status_code == 201
    evento_anterior = CorreoOutbox.objects.get(tipo=CorreoOutbox.Tipo.INVITACION)
    smtp_iniciado = Event()
    continuar_smtp = Event()
    reemplazo_iniciado = Event()
    reemplazo_terminado = Event()
    orden = []
    envio_original = EmailMessage.send

    def smtp_lento(mensaje, *args, **kwargs):
        smtp_iniciado.set()
        assert continuar_smtp.wait(timeout=10)
        aceptados = envio_original(mensaje, *args, **kwargs)
        orden.append("smtp_aceptado")
        return aceptados

    monkeypatch.setattr(EmailMessage, "send", smtp_lento)

    def entregar():
        close_old_connections()
        try:
            return procesar_siguiente_correo()
        finally:
            close_old_connections()

    def reemplazar():
        close_old_connections()
        try:
            cliente_reemplazo, csrf_reemplazo = _cliente_con_csrf(administrador)
            reemplazo_iniciado.set()
            respuesta = _crear_invitacion(cliente_reemplazo, csrf_reemplazo)
            orden.append("reemplazo_confirmado")
            return respuesta.status_code
        finally:
            reemplazo_terminado.set()
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as ejecutor:
        entrega = ejecutor.submit(entregar)
        assert smtp_iniciado.wait(timeout=10)
        reemplazo = ejecutor.submit(reemplazar)
        assert reemplazo_iniciado.wait(timeout=10)
        assert not reemplazo_terminado.wait(timeout=0.25)
        continuar_smtp.set()
        assert entrega.result(timeout=10) is True
        assert reemplazo.result(timeout=10) == 201

    assert orden == ["smtp_aceptado", "reemplazo_confirmado"]
    evento_anterior.refresh_from_db()
    assert evento_anterior.estado == CorreoOutbox.Estado.ENVIADO
    assert InvitacionCuenta.objects.get(pk=evento_anterior.invitacion_id).estado == InvitacionCuenta.Estado.REVOCADA
    monkeypatch.undo()
    call_command("run_email_outbox", once=True, poll_interval=0.1)
    assert len(mail.outbox) == 2


def test_error_de_base_de_datos_en_limite_no_envia_correo(monkeypatch):
    from django.db import OperationalError

    cliente, token_csrf = _cliente_con_csrf()

    def fallar_registro(*args, **kwargs):
        raise OperationalError("fallo sintético de base de datos")

    monkeypatch.setattr("config.vistas_cuentas._registrar_solicitud_recuperacion", fallar_registro)
    respuesta = cliente.post(
        "/api/v1/auth/recuperacion/solicitar/",
        data=json.dumps({"correo": "persona@example.test"}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )

    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "detail": "Si existe una cuenta activa con ese correo, enviaremos instrucciones para recuperar el acceso."
    }
    assert "no-store" in respuesta["Cache-Control"]
    assert mail.outbox == []


def test_comando_limpia_contadores_vencidos_sin_afectar_ventanas_activas():
    ahora = timezone.now()
    vencido = LimiteSolicitudRecuperacion.objects.create(
        clave_hash="a" * 64,
        ventana_inicio=ahora - timedelta(minutes=2 * 60 + 1),
        solicitudes=2,
    )
    vigente = LimiteSolicitudRecuperacion.objects.create(
        clave_hash="b" * 64,
        ventana_inicio=ahora - timedelta(minutes=5),
        solicitudes=1,
    )

    call_command("limpiar_limites_recuperacion")

    assert not LimiteSolicitudRecuperacion.objects.filter(pk=vencido.pk).exists()
    assert LimiteSolicitudRecuperacion.objects.filter(pk=vigente.pk).exists()


def test_usuario_inactivo_no_puede_iniciar_sesion():
    usuario = get_user_model().objects.create_user(
        email="inactivo@example.test", password="Contrasena-segura-42", display_name="Inactivo", is_active=False,
    )
    cliente, token_csrf = _cliente_con_csrf()
    respuesta = cliente.post(
        "/api/v1/auth/login/",
        data=json.dumps({"email": usuario.email, "password": "Contrasena-segura-42"}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=token_csrf,
    )
    assert respuesta.status_code == 401
    assert cliente.get("/api/v1/auth/session/").json()["authenticated"] is False


@override_settings(AXES_FAILURE_LIMIT=2, AXES_COOLOFF_TIME=timedelta(minutes=15))
def test_intentos_repetidos_bloquean_el_login_json():
    usuario = get_user_model().objects.create_user(
        email="protegido@example.test", password="Contrasena-segura-42", display_name="Protegido",
    )
    cliente, token_csrf = _cliente_con_csrf()
    estados = []
    for _ in range(4):
        respuesta = cliente.post(
            "/api/v1/auth/login/",
            data=json.dumps({"email": usuario.email, "password": "incorrecta"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token_csrf,
        )
        estados.append(respuesta.status_code)
        if respuesta.status_code == 429:
            break
    assert 429 in estados

@override_settings(
    AXES_FAILURE_LIMIT=2,
    AXES_COOLOFF_TIME=timedelta(minutes=15),
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)
def test_intentos_repetidos_tambien_bloquean_django_admin(administrador):
    cliente, token_csrf = _cliente_con_csrf()
    estados = []
    for _ in range(4):
        respuesta = cliente.post(
            "/admin/login/?next=/admin/",
            data={"username": administrador.email, "password": "incorrecta", "next": "/admin/"},
            HTTP_X_CSRFTOKEN=token_csrf,
        )
        estados.append(respuesta.status_code)
        if respuesta.status_code == 429:
            break
    assert 429 in estados
