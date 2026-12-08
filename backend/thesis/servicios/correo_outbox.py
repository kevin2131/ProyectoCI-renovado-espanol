"""Reclamo y entrega durable de correos de cuenta."""

import base64
import hashlib
import hmac
from datetime import timedelta
import logging
import uuid
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMessage
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from thesis.models import CorreoOutbox, InvitacionCuenta


logger = logging.getLogger(__name__)
_INTENTOS_MAXIMOS = 5
_DEMORA_REINTENTO_SEGUNDOS = 30
_LEASE_SEGUNDOS = 300


def _url_frontend(ruta):
    return f"{settings.TESISMCP_URL_APLICACION}{ruta}"


def _fernet_invitaciones() -> Fernet:
    """Deriva una clave Fernet estable de SECRET_KEY sin guardarla en la base."""
    material = b"TesisMCP/email-outbox/invitacion/v1\0" + settings.SECRET_KEY.encode("utf-8")
    clave = base64.urlsafe_b64encode(hashlib.sha256(material).digest())
    return Fernet(clave)


def cifrar_token_invitacion(token: str) -> str:
    return _fernet_invitaciones().encrypt(token.encode("utf-8")).decode("ascii")


def descifrar_token_invitacion(token_cifrado: str) -> str:
    return _fernet_invitaciones().decrypt(token_cifrado.encode("ascii")).decode("utf-8")


@transaction.atomic
def _reclamar_correo(ahora=None):
    ahora = ahora or timezone.now()
    correo = (
        CorreoOutbox.objects.select_for_update(skip_locked=True)
        .filter(
            Q(estado=CorreoOutbox.Estado.PENDIENTE, disponible_en__lte=ahora)
            | Q(estado=CorreoOutbox.Estado.EN_PROCESO, lease_expira_en__lte=ahora)
        )
        .order_by("creado_en", "id")
        .first()
    )
    if correo is None:
        return None
    token_lease = uuid.uuid4()
    correo.estado = CorreoOutbox.Estado.EN_PROCESO
    correo.intentos += 1
    correo.lease_token = token_lease
    correo.lease_expira_en = ahora + timedelta(seconds=_LEASE_SEGUNDOS)
    correo.save(update_fields=["estado", "intentos", "lease_token", "lease_expira_en", "actualizado_en"])
    return {
        "id": correo.pk,
        "lease_token": token_lease,
        "destinatario": correo.destinatario,
        "intento": correo.intentos,
        "tipo": correo.tipo,
        "invitacion_id": correo.invitacion_id,
    }


def _destinatario_recuperacion(destinatario):
    formulario = PasswordResetForm({"email": destinatario})
    if not formulario.is_valid():
        return None
    # User.email es único en el modelo vigente; usar el formulario Django
    # conserva sus reglas de cuenta activa y contraseña utilizable.
    return next(formulario.get_users(destinatario), None)


def _enviar_recuperacion(usuario, correo_id):
    uid = urlsafe_base64_encode(force_bytes(usuario.pk))
    token = default_token_generator.make_token(usuario)
    enlace = _url_frontend(
        f"/cuenta/restablecer-contrasena#uid={quote(uid, safe='')}&token={quote(token, safe='')}"
    )
    mensaje = EmailMessage(
        "Recupera tu contraseña de TesisMCP",
        "Recibimos una solicitud para cambiar la contraseña de tu cuenta. "
        f"Si la hiciste tú, abre este enlace de un solo uso:\n{enlace}\n\n"
        "Si no solicitaste el cambio, ignora este mensaje.",
        settings.DEFAULT_FROM_EMAIL,
        [usuario.email],
        headers={"Message-ID": f"<tesismcp-outbox-{correo_id}@localhost>"},
    )
    aceptados = mensaje.send(fail_silently=False)
    if aceptados != 1:
        raise RuntimeError("SMTP_NO_ACEPTO_MENSAJE")


def _marcar_invitacion_cancelada(correo, codigo_error, ahora):
    correo.estado = CorreoOutbox.Estado.CANCELADO
    correo.destinatario = ""
    correo.token_cifrado = ""
    correo.lease_token = None
    correo.lease_expira_en = None
    correo.codigo_error = codigo_error
    correo.actualizado_en = ahora
    correo.save(update_fields=[
        "estado", "destinatario", "token_cifrado", "lease_token", "lease_expira_en",
        "codigo_error", "actualizado_en",
    ])


def cancelar_correo_invitacion(invitacion_id, codigo_error="INVITATION_INVALIDATED"):
    """Cancela el correo aún no aceptado por SMTP; llamar con la invitación bloqueada."""
    ahora = timezone.now()
    return CorreoOutbox.objects.filter(
        invitacion_id=invitacion_id,
        estado__in=(CorreoOutbox.Estado.PENDIENTE, CorreoOutbox.Estado.EN_PROCESO),
    ).update(
        estado=CorreoOutbox.Estado.CANCELADO,
        destinatario="",
        token_cifrado="",
        lease_token=None,
        lease_expira_en=None,
        codigo_error=codigo_error,
        actualizado_en=ahora,
    )


def _procesar_invitacion(correo_id, token_lease, invitacion_id):
    """Envía con la fila de invitación bloqueada hasta confirmar SMTP y SENT.

    El bloqueo serializa envío con revocación, reemplazo, aceptación y expiración:
    quien confirme primero impide que la otra operación observe un estado intermedio.
    """
    with transaction.atomic():
        invitacion = None
        if invitacion_id is not None:
            invitacion = (
                InvitacionCuenta.objects.select_for_update()
                .filter(pk=invitacion_id)
                .first()
            )
        correo = (
            CorreoOutbox.objects.select_for_update()
            .filter(pk=correo_id, tipo=CorreoOutbox.Tipo.INVITACION)
            .first()
        )
        if correo is None or correo.estado != CorreoOutbox.Estado.EN_PROCESO or correo.lease_token != token_lease:
            return False
        ahora = timezone.now()
        if invitacion is None:
            _marcar_invitacion_cancelada(correo, "INVITATION_MISSING", ahora)
            return True
        if invitacion.estado != InvitacionCuenta.Estado.PENDIENTE:
            _marcar_invitacion_cancelada(correo, "INVITATION_INVALIDATED", ahora)
            return True
        if invitacion.expira_en <= ahora:
            invitacion.estado = InvitacionCuenta.Estado.EXPIRADA
            invitacion.save(update_fields=["estado"])
            _marcar_invitacion_cancelada(correo, "INVITATION_EXPIRED", ahora)
            return True
        try:
            token = descifrar_token_invitacion(correo.token_cifrado)
        except (InvalidToken, UnicodeDecodeError, ValueError):
            _marcar_invitacion_cancelada(correo, "INVITATION_TOKEN_INVALID", ahora)
            return True
        hash_token = hashlib.sha256(token.encode("utf-8")).hexdigest()
        if not hmac.compare_digest(hash_token, invitacion.hash_token):
            _marcar_invitacion_cancelada(correo, "INVITATION_TOKEN_INVALID", ahora)
            return True

        enlace = _url_frontend(f"/cuenta/aceptar-invitacion#token={quote(token, safe='')}")
        mensaje = EmailMessage(
            "Invitación para crear tu cuenta de TesisMCP",
            "Recibiste una invitación para crear una cuenta de TesisMCP.\n\n"
            f"Abre este enlace para verificar tu correo y elegir tu contraseña:\n{enlace}\n\n"
            f"El enlace vence en {settings.TESISMCP_HORAS_VALIDEZ_INVITACION} horas y solo se puede usar una vez.",
            settings.DEFAULT_FROM_EMAIL,
            [invitacion.correo],
            headers={"Message-ID": f"<tesismcp-invitacion-{correo.pk}@localhost>"},
        )
        aceptados = mensaje.send(fail_silently=False)
        if aceptados != 1:
            raise RuntimeError("SMTP_NO_ACEPTO_MENSAJE")

        ahora = timezone.now()
        correo.estado = CorreoOutbox.Estado.ENVIADO
        correo.destinatario = ""
        correo.token_cifrado = ""
        correo.lease_token = None
        correo.lease_expira_en = None
        correo.enviado_en = ahora
        correo.codigo_error = ""
        correo.actualizado_en = ahora
        correo.save(update_fields=[
            "estado", "destinatario", "token_cifrado", "lease_token", "lease_expira_en",
            "enviado_en", "codigo_error", "actualizado_en",
        ])
    return True


def _finalizar(correo_id, token_lease, estado, *, ahora=None, codigo_error=""):
    ahora = ahora or timezone.now()
    cambios = {
        "estado": estado,
        "lease_token": None,
        "lease_expira_en": None,
        "actualizado_en": ahora,
        "codigo_error": codigo_error,
    }
    if estado in (
        CorreoOutbox.Estado.ENVIADO,
        CorreoOutbox.Estado.OMITIDO,
        CorreoOutbox.Estado.FALLIDO,
        CorreoOutbox.Estado.CANCELADO,
    ):
        cambios["destinatario"] = ""
        cambios["token_cifrado"] = ""
    if estado == CorreoOutbox.Estado.ENVIADO:
        cambios["enviado_en"] = ahora
    return CorreoOutbox.objects.filter(
        pk=correo_id,
        estado=CorreoOutbox.Estado.EN_PROCESO,
        lease_token=token_lease,
    ).update(**cambios)


def _reprogramar_fallo(correo_id, token_lease, intento):
    if intento >= _INTENTOS_MAXIMOS:
        _finalizar(
            correo_id,
            token_lease,
            CorreoOutbox.Estado.FALLIDO,
            codigo_error="SMTP_FAILURE",
        )
        return
    demora = min(_DEMORA_REINTENTO_SEGUNDOS * (2 ** (intento - 1)), 3600)
    ahora = timezone.now()
    CorreoOutbox.objects.filter(
        pk=correo_id,
        estado=CorreoOutbox.Estado.EN_PROCESO,
        lease_token=token_lease,
    ).update(
        estado=CorreoOutbox.Estado.PENDIENTE,
        disponible_en=ahora + timedelta(seconds=demora),
        lease_token=None,
        lease_expira_en=None,
        codigo_error="SMTP_FAILURE",
        actualizado_en=ahora,
    )


def procesar_siguiente_correo():
    """Procesa un elemento; la entrega lleva lease y finalización cercada por token."""
    reclamo = _reclamar_correo()
    if reclamo is None:
        return False
    correo_id = reclamo["id"]
    token_lease = reclamo["lease_token"]
    intento = reclamo["intento"]
    try:
        if reclamo["tipo"] == CorreoOutbox.Tipo.INVITACION:
            return _procesar_invitacion(correo_id, token_lease, reclamo["invitacion_id"])
        usuario = _destinatario_recuperacion(reclamo["destinatario"])
        if usuario is None:
            _finalizar(correo_id, token_lease, CorreoOutbox.Estado.OMITIDO)
            return True
        _enviar_recuperacion(usuario, correo_id)
    except Exception:
        logger.warning("Falló la entrega de un correo de cuenta; se programará reintento si corresponde.")
        _reprogramar_fallo(correo_id, token_lease, intento)
        return True
    _finalizar(correo_id, token_lease, CorreoOutbox.Estado.ENVIADO)
    return True
